/* 法律法规汇编 PWA service worker
 * 策略：在线优先，成功响应写入缓存；离线时回退到最近一次缓存。
 * 只缓存本站 GET 资源（目录、正文 JSON、页面与静态文件），不碰同步/版本接口。
 */
var VERSION = "20261215f";
var CACHE_PREFIX = "law-shell-";
var CACHE = CACHE_PREFIX + VERSION;

var CORE = [
  "./",
  "./index.html",
  "./manifest.webmanifest",
  "./assets/styles.css",
  "./assets/config.js",
  "./assets/app.js",
  "./assets/icons/icon-192.png",
  "./assets/icons/icon-512.png",
  "./assets/icons/icon-maskable-512.png",
  "./assets/icons/apple-touch-icon.png",
  "./data/catalog.js",
  "./data/official-catalog.js",
];

function coreUrl(path) {
  return new URL(path, self.registration.scope).href;
}

self.addEventListener("install", function (event) {
  event.waitUntil(
    caches.open(CACHE).then(function (cache) {
      return Promise.all(
        CORE.map(function (path) {
          var url = coreUrl(path);
          return fetch(new Request(url, { cache: "reload" })).then(function (resp) {
            if (!resp.ok) throw new Error("precache failed: " + path + " " + resp.status);
            return cache.put(url, resp);
          });
        })
      );
    }).then(function () {
      return self.skipWaiting();
    })
  );
});

self.addEventListener("activate", function (event) {
  event.waitUntil(
    caches.keys().then(function (keys) {
      return Promise.all(
        keys.map(function (key) {
          if (key.indexOf(CACHE_PREFIX) === 0 && key !== CACHE) return caches.delete(key);
          return null;
        })
      );
    }).then(function () {
      return self.clients.claim();
    })
  );
});

self.addEventListener("fetch", function (event) {
  var req = event.request;
  if (req.method !== "GET") return;

  var url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  if (url.href.indexOf(self.registration.scope) !== 0) return;
  if (url.pathname.indexOf("/api/") !== -1) return;

  // 页面导航：在线优先，离线回退到首页壳。
  if (req.mode === "navigate") {
    event.respondWith(
      fetch(req).then(function (resp) {
        if (resp.ok) {
          var copy = resp.clone();
          caches.open(CACHE).then(function (cache) {
            return cache.put(coreUrl("./index.html"), copy);
          });
        }
        return resp;
      }).catch(function () {
        return caches.match(coreUrl("./index.html")).then(function (hit) {
          return hit || caches.match(coreUrl("./"));
        });
      })
    );
    return;
  }

  // 其他本站资源：在线优先；成功则更新缓存，失败读缓存（忽略 ?v= 查询串）。
  event.respondWith(
    fetch(req).then(function (resp) {
      if (resp.ok && resp.type === "basic") {
        var copy = resp.clone();
        var key = url.origin + url.pathname;
        caches.open(CACHE).then(function (cache) {
          return cache.put(key, copy);
        });
      }
      return resp;
    }).catch(function () {
      return caches.match(req, { ignoreSearch: true }).then(function (hit) {
        return hit || Response.error();
      });
    })
  );
});
