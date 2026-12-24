"""A website of our own on this computer: the pages of pages.py (1 to 25), and those that move (26 to 38), with slow pictures, feeds without an end and a frame of another site. Nothing comes from the net."""
import http.server, os, re, sys, threading, time
here = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, here)
import pages
from pages import paragraphs, text

NAV = "".join("<a href='#' style='margin-right:18px;color:#1d4ed8'>%s</a>" % w for w in ("Home", "News", "Boats", "Weather"))
BAR = "position:%s;left:0;right:0;%s:0;height:56px;line-height:56px;padding:0 18px;background:#fff;border-%s:1px solid #ccc;z-index:5"
def numbered(n, words=60): return "".join("<p>%d. %s</p>" % (i + 1, text(words, i + 1)) for i in range(n))
def blocks(n): return "".join("<section style='height:100vh;box-sizing:border-box;padding:40px 18px;border-bottom:1px solid #999;scroll-snap-align:start'><h1>Part %d</h1>%s</section>" % (i + 1, paragraphs(3, 40)) for i in range(n))
FEED = """<div id=feed>%s</div><div id=end style='height:1px'></div><script>let n=12,busy=false;const more=async()=>{if(busy)return;busy=true;const r=await fetch('/more?'+n);feed.insertAdjacentHTML('beforeend',await r.text());n+=12;busy=false};%s</script>"""
def items(a, b): return "".join("<article style='border:1px solid #ddd;border-radius:10px;padding:12px;margin:14px 0'><b>Number %d</b><p>%s</p></article>" % (i, text(35, i + 1)) for i in range(a, b))


def late(ms): return "<h1>It comes late</h1><img src='slow/%d/spring.jpg' style='width:100%%'>" % ms + numbered(12) + "<img src='slow/%d/walk.jpg' style='width:100%%'>" % (ms * 3 // 2) + numbered(25)


def moving():
    """name, style of the body, inside: the situations 26 to 38 of SITUATIONS.md, some of them in two kinds."""
    yield "short", "", "<h1>Hello</h1>" + paragraphs(1)
    yield "long", "", "<h1>Thirty screens</h1>" + numbered(130)
    yield "endless", "", FEED % (items(0, 12), "new IntersectionObserver(e=>e[0].isIntersecting&&more(),{rootMargin:'600px'}).observe(end)")
    yield "endless-scroll", "", FEED % (items(0, 12), "addEventListener('scroll',()=>{if(scrollY+innerHeight*2>document.body.scrollHeight)more()})")
    yield "bar-top", "padding-top:74px", "<header style='%s'>%s</header>" % (BAR % ("fixed", "top", "bottom"), NAV) + numbered(40)
    yield "bar-sticks", "padding:0", "<div style='background:#eef;padding:30px 18px'><h1>A large head</h1></div><header style='%s'>%s</header><div style='padding:0 18px'>%s</div>" % (BAR % ("sticky", "top", "bottom"), NAV, "".join(
        "<h2 style='position:sticky;top:56px;background:#fff;margin:0;padding:10px 0;border-bottom:1px solid #eee'>Chapter %d</h2>%s" % (i + 1, paragraphs(6)) for i in range(6)))
    yield "bar-hides", "padding-top:74px", "<header id=h style='%s;transition:transform .3s'>%s</header>" % (BAR % ("fixed", "top", "bottom"), NAV) + numbered(40) + "<script>let y=0;addEventListener('scroll',()=>{h.style.transform=scrollY>y?'translateY(-100%)':'none';y=scrollY})</script>"
    yield "bar-low", "padding-bottom:90px", "<nav style='%s'>%s</nav>" % (BAR % ("fixed", "bottom", "top"), NAV) + numbered(40)
    yield "restless", "", "<canvas id=c width=1000 height=500 style='width:100%'></canvas>" + numbered(60) + \
        "<script>const x=c.getContext('2d');let t=0;(function f(){t++;x.fillStyle='#fff';x.fillRect(0,0,1000,500);x.fillStyle='#236';for(let i=0;i<9;i++)x.fillRect((i*111+t*4)%1000,i*50,90,40);requestAnimationFrame(f)})()</script>"
    yield "bar-snow", "padding-top:74px", "<header style='%s'>%s</header>" % (BAR % ("fixed", "top", "bottom"), NAV) + "<canvas id=c width=1072 height=280 style='position:fixed;left:0;top:0;width:100%;height:140px;pointer-events:none;z-index:9'></canvas>" + numbered(40) + \
        "<script>const x=c.getContext('2d');let t=0;setInterval(()=>{t++;x.clearRect(0,0,1072,280);x.fillStyle='#9ab';for(let i=0;i<14;i++)x.fillRect((i*83+t)%1072,(i*47+t*3)%280,6,6)},100)</script>"
    yield "chat-button", "", "<button style='position:fixed;right:16px;bottom:20px;width:60px;height:60px;border-radius:50%;background:#2563eb;color:#fff;border:0;font-size:26px'>?</button>" + numbered(40)
    yield "cookie", "", "<div style='position:fixed;left:12px;right:12px;bottom:12px;background:#fff;border:1px solid #888;border-radius:12px;padding:16px;box-shadow:0 4px 20px #0004' id=box>%s<br><br><button onclick='box.remove()'>No</button> <button onclick='box.remove()'>Yes</button></div>" % text(30) + numbered(40)
    yield "cookie-frame", "", "<iframe src='http://localhost:PORT/asks.html' style='position:fixed;left:0;right:0;bottom:0;width:100%;height:220px;border:0;border-top:1px solid #555;background:#fff'></iframe>" + numbered(40)
    yield "cookie-over", "", "<div id=box style='position:fixed;inset:0;background:#0008;z-index:9'><div style='background:#fff;margin:160px 24px;padding:20px;border-radius:12px'><h2>We ask first</h2>%s<br><br><button onclick='box.remove()' style='padding:12px 20px'>Go on</button></div></div>" % text(40) + numbered(40)
    yield "list-inside", "", paragraphs(2) + "<div style='height:300px;overflow:auto;border:1px solid #888;padding:10px'>%s</div>" % numbered(12, 30) + numbered(30)
    yield "chat", "margin:0;padding:0;height:100vh;display:flex;flex-direction:column", "<header style='padding:16px;border-bottom:1px solid #ccc'><b>A talk</b></header><div id=list style='flex:1;overflow-y:auto;padding:0 18px'>%s</div><footer style='padding:14px;border-top:1px solid #ccc'><input style='width:90%%;font-size:16px;padding:8px' placeholder='Say something'></footer>" % numbered(40, 30)
    yield "sideways", "", "<h2>A wide table</h2><table style='border-collapse:collapse;white-space:nowrap'>%s</table>" % "".join("<tr>%s</tr>" % "".join("<td style='border:1px solid #bbb;padding:8px 14px'>%d, %s</td>" % (i * j, text(2, i + j)) for j in range(9)) for i in range(60))
    yield "late", "", late(900)
    yield "lazy", "", "".join("<p>%s</p><img loading=lazy src='slow/%d/%s.jpg?%d' style='width:100%%;aspect-ratio:3/2;object-fit:cover'>" % (text(25, i), 150 + i * 37 % 200, ("spring", "tetons", "earth", "pearl", "walk")[i % 5], i) for i in range(24))
    yield "appears", "", "<style>.r{opacity:0;transform:translateY(40px);transition:all .7s}.r.on{opacity:1;transform:none}@keyframes k{from{opacity:0}to{opacity:1}}.on b{animation:k .8s}</style>" + "".join("<div class=r><p><b>%d.</b> %s</p></div>" % (i, text(50, i)) for i in range(60)) + \
        "<script>const o=new IntersectionObserver(e=>e.forEach(x=>x.isIntersecting&&x.target.classList.add('on')));document.querySelectorAll('.r').forEach(e=>o.observe(e))</script>"
    yield "snap", "margin:0;padding:0", "<style>html{scroll-snap-type:y mandatory}</style>" + blocks(9)
    yield "snap-inside", "margin:0;padding:0", "<main style='height:100vh;overflow-y:scroll;scroll-snap-type:y mandatory'>%s</main>" % blocks(9)
    yield "leads", "", numbered(60) + "<script>let to=0,on=false;const step=()=>{const d=to-scrollY;if(Math.abs(d)<1){on=false;return}scrollTo(0,scrollY+d*.15);requestAnimationFrame(step)};addEventListener('wheel',e=>{e.preventDefault();if(!on){to=scrollY;on=true;requestAnimationFrame(step)}to=Math.max(0,to+e.deltaY)},{passive:false})</script>"
    yield "leads-all", "margin:0;padding:0;overflow:hidden;height:100vh", "<div id=all style='padding:0 18px'>%s</div><script>let y=0;addEventListener('wheel',e=>{y=Math.max(0,Math.min(all.offsetHeight-innerHeight,y+e.deltaY));all.style.transform='translateY(-'+y+'px)'})</script>" % numbered(60)


def make(folder):
    """Writes all pages, gives (names of 1 to 25, names of 26 to 38)."""
    first, more = pages.make(folder), []
    for name, style, body in moving(): open(os.path.join(folder, name + ".html"), "w").write(pages.FRAME % (name, style, body)); more.append(name)
    open(os.path.join(folder, "asks.html"), "w").write(pages.FRAME % ("asks", "", "<p>%s</p><button onclick='document.title=\"no\"'>No</button> <button>Yes</button>" % text(30)))
    open(os.path.join(folder, "opener.html"), "w").write(pages.FRAME % ("opener", "", numbered(12) + "<p><a href='long.html' target=_blank>Another page</a></p>" + numbered(12)))
    open(os.path.join(folder, "later.html"), "w").write(pages.FRAME % ("later", "", late(2500)))
    return first, more


class Site:
    def __init__(self, folder):
        site, self.asked, self.folder = self, [], folder
        class Answers(http.server.SimpleHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            def log_message(*a): pass
            def do_GET(s):
                path = s.path.split("?")[0]; site.asked.append((time.time(), s.path)); m = re.match(r"/slow/(\d+)/(.*)", path)
                if m: time.sleep(int(m[1]) / 1000); s.path = path = "/photos/" + m[2]
                if path == "/hangs.html": time.sleep(4)
                if path == "/hangs-long.html": time.sleep(13)
                if path == "/huge.html":                                 # 100 MB
                    one = ("<p>%s</p>" % text(150)).encode() * 100; s.send_response(200); s.send_header("Content-Type", "text/html; charset=utf-8"); s.send_header("Connection", "close"); s.end_headers(); s.wfile.write((pages.FRAME % ("huge", "", "")).encode())
                    for _ in range(100_000_000 // len(one)): s.wfile.write(one)
                    s.close_connection = True; return
                if path == "/hangs-up": s.close_connection = True; return
                if path == "/nothing": s.send_response(204); s.end_headers(); return
                if path == "/circle": s.send_response(302); s.send_header("Location", "/circle"); s.send_header("Content-Length", "0"); s.end_headers(); return
                if path == "/refuses": s.send_response(403); s.send_header("Content-Length", "0"); s.end_headers(); return
                if path == "/file.zip": s.send_response(200); s.send_header("Content-Disposition", "attachment"); s.send_header("Content-Length", "3"); s.end_headers(); s.wfile.write(b"zip"); return
                if path == "/more": time.sleep(.12); n = int(s.path.split("?")[1]); s.gives(items(n, n + 12).encode(), "text/html")
                elif path.endswith((".mp4", ".vtt")): s.film(path)
                elif path.endswith(".html") and os.path.exists(folder + path): s.gives(open(folder + path).read().replace("PORT", str(site.port)).encode(), "text/html")
                else: super().do_GET()
            def gives(s, b, kind): s.send_response(200); s.send_header("Content-Type", kind + "; charset=utf-8"); s.send_header("Content-Length", str(len(b))); s.end_headers(); s.wfile.write(b)
            def film(s, path):
                """In pieces, as a player asks for them. /drip/...: 60 kB a second only."""
                slow = path.startswith("/drip/"); d = open(folder + "/films/" + path.split("/")[-1], "rb").read(); n = len(d); m = re.match(r"bytes=(\d+)-(\d*)", s.headers.get("Range") or "")
                if m: a = int(m[1]); d = d[a:int(m[2]) + 1 if m[2] else n]; s.send_response(206); s.send_header("Content-Range", "bytes %d-%d/%d" % (a, a + len(d) - 1, n))
                else: s.send_response(200)
                s.send_header("Accept-Ranges", "bytes"); s.send_header("Content-Type", "video/mp4" if path.endswith("mp4") else "text/vtt"); s.send_header("Content-Length", str(len(d))); s.end_headers()
                for i in range(0, len(d), 12000 if slow else 1 << 20): s.wfile.write(d[i:i + (12000 if slow else 1 << 20)]); slow and time.sleep(.2)
            def translate_path(s, path): return folder + path.split("?")[0]
        class Server(http.server.ThreadingHTTPServer):
            daemon_threads, request_queue_size = True, 64
            def handle_error(*a): pass                   # Chrome hangs up when it goes on to another page
        self.server = Server(("127.0.0.1", 0), Answers); self.port = self.server.server_port; self.at = "http://127.0.0.1:%d/" % self.port
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
