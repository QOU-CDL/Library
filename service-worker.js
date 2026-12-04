// service-worker.js
// Place this at the repo root, next to index.html and manifest.json.
//
// Three jobs:
//  1. Cache the app shell (index.html, data files, icons) so the homepage
//     itself — fully working, not just a blank shell — loads offline, and
//     makes the site installable (required for beforeinstallprompt to fire).
//  2. Proactively cache every "public" book's cover + content at install
//     time, since public books are meant to be available to every student
//     unconditionally, any time — including the very first offline launch,
//     before the student has tapped anything.
//  3. Let the homepage explicitly cache any other single book's content when
//     the student taps "تحميل للعمل بدون إنترنت", and serve any already-
//     cached book content when the network is unavailable.

const SHELL_CACHE = "library-shell-v1";
const SHELL_FILES = [
  "./",
  "./index.html",
  "./manifest.webmanifest",
  "./manifest.json",
  "./sections.json",
  "./university-logo.png",
  "./icon-192.png",
  "./icon-512.png",
  "./icon-192-maskable.png",
  "./icon-512-maskable.png",
];

async function precachePublicBooks(cache) {
  try {
    const res = await fetch("./manifest.json");
    if (!res.ok) return;
    const manifest = await res.json();
    const publicBooks = manifest.books.filter((b) => b.section_path[0] === "public");
    const urls = publicBooks.flatMap((b) => [b.path + b.cover_image, b.path + "index.html"]);
    await Promise.all(
      urls.map((url) => fetch(url).then((r) => { if (r.ok) cache.put(url, r); }).catch(() => {}))
    );
  } catch (e) {
    // offline during install, or manifest missing — app shell still works, just not the covers yet
  }
}

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(SHELL_CACHE).then(async (cache) => {
      await cache.addAll(SHELL_FILES);
      await precachePublicBooks(cache);
    })
  );
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((names) =>
      Promise.all(
        names
          .filter((n) => n !== SHELL_CACHE && n.startsWith("library-"))
          .filter((n) => !n.startsWith("book-")) // book caches are cleaned up explicitly, not on every activate
          .map((n) => caches.delete(n))
      )
    )
  );
  self.clients.claim();
});

// ---- Per-book offline download ----
// The page sends: navigator.serviceWorker.controller.postMessage({
//   type: "CACHE_BOOK", bookId: "public/0101", path: "public/0101/"
// })
// We fetch the book's entry page now so it's available offline immediately,
// even before the student opens it. If the book later references its own
// images/CSS/JS, those get cached automatically too (see fetch handler below)
// the first time the student actually opens the book while online.
self.addEventListener("message", (event) => {
  const msg = event.data || {};
  if (msg.type === "CACHE_BOOK" && msg.path) {
    event.waitUntil(cacheBook(msg.bookId, msg.path));
  }
  if (msg.type === "REMOVE_BOOK" && msg.bookId) {
    event.waitUntil(caches.delete(bookCacheName(msg.bookId)));
  }
});

function bookCacheName(bookId) {
  return "book-" + bookId.replace(/\//g, "_");
}

async function cacheBook(bookId, path) {
  const cache = await caches.open(bookCacheName(bookId));
  try {
    const res = await fetch(path + "index.html");
    if (res.ok) await cache.put(path + "index.html", res.clone());
  } catch (e) {
    // offline already, or path wrong — nothing more we can do right now
  }
}

// ---- Runtime caching for book content ----
// Cache-first for anything under a book's own path once it's been fetched
// once; this opportunistically picks up a book's images/CSS/JS as the
// student actually reads it, without needing a hand-maintained file list.
self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  if (url.origin !== self.location.origin) return; // only handle our own content

  const isBookAsset = /\/[^/]+\/[0-9]{4}\//.test(url.pathname); // .../<section>/<course_number>/...

  if (isBookAsset) {
    event.respondWith(
      caches.match(event.request).then((cached) => {
        const networkFetch = fetch(event.request)
          .then((res) => {
            if (res.ok) {
              const sectionMatch = url.pathname.match(/\/([^/]+\/[0-9]{4})\//);
              const bookId = sectionMatch ? sectionMatch[1] : "misc";
              caches.open(bookCacheName(bookId)).then((cache) => cache.put(event.request, res.clone()));
            }
            return res;
          })
          .catch(() => cached); // offline -> fall back to cache
        return cached || networkFetch;
      })
    );
    return;
  }

  // App shell / everything else: cache-first, falling back to network
  event.respondWith(
    caches.match(event.request).then((cached) => cached || fetch(event.request))
  );
});
