"""Films of our own, whose pictures carry their number, and pages with every kind of player (SITUATIONS.md, 54 and 55). Nothing comes from the net."""
import os, subprocess
import pages
from pages import paragraphs, text

FF = ["ffmpeg", "-nostdin", "-v", "error", "-y"]
BITS = 10                       # the number of a picture, along its upper edge: one square pair that says which is black, then ten more: left black and right white is a one
H264 = ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "22", "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-c:a", "aac", "-b:a", "48k"]
PIECES = ["-movflags", "frag_keyframe+empty_moov+default_base_moof"]


def make(folder, only=None):
    """{name: (seconds, pictures a second, wide, high)}. They lie in folder/films; those that are there are kept. only: these names."""
    os.makedirs(folder + "/films", exist_ok=True); films = {}
    def film(name, size="1280x720", rate=30, seconds=20, sound=True, more=("-movflags", "+faststart"), look="testsrc2=s=%s:r=%g", tone="sine=f=440:r=44100"):
        w, h = map(int, size.split("x")); films[name] = seconds, rate, w, h; path = "%s/films/%s.mp4" % (folder, name)
        if os.path.exists(path) or only and name not in only: return
        cell = w / (2 * BITS + 2); one = "floor(X/%g)" % cell; code = "(N+floor(N/2)-2*bitand(N,floor(N/2)))"; bit = "if(lt(%s,2),1,mod(floor(%s/pow(2,floor(%s/2)-1)),2))" % (one, code, one)      # (the first pair is a one. From one picture to the next only one pair changes: the glass shows some of both)
        bars = "geq=lum='if(lt(Y,%d),if(eq(mod(%s,2),%s),235,16),lum(X,Y))':cb='if(lt(Y,%d),128,cb(X,Y))':cr='if(lt(Y,%d),128,cr(X,Y))'" % (h // 12, one, "(" + bit + ")", h // 24, h // 24)
        subprocess.run([*FF, "-f", "lavfi", "-i", look % (size, rate), *(["-f", "lavfi", "-i", tone] if sound else []), "-t", str(seconds), "-vf", bars, "-g", str(int(rate)), *more, *H264, path + ".new.mp4"], check=True); os.replace(path + ".new.mp4", path)
    film("wide"); film("wide-pieces", more=PIECES); film("upright", "720x1280"); film("upright-pieces", "720x1280", more=PIECES); film("other", rate=24, seconds=12, look="gradients=s=%s:r=%g:n=5:speed=.02:seed=3"); film("ad", rate=25, seconds=6, look="mandelbrot=s=%s:rate=%g")
    for rate in (5, 24, 50, 60): film("at%d" % rate, "640x360", rate, 10)
    film("long", "640x360", 24, 40); film("noise", "960x540", 30, 12, look="nullsrc=s=%s:r=%g,geq=lum='128+90*sin(X/60+N/9)':cb=128:cr=128,noise=alls=70:allf=t")
    film("beeps", tone="aevalsrc='.8*sin(2*PI*880*t)*lt(mod(t,1),.06)':s=44100")
    film("silent", sound=False, seconds=10); film("small", "320x240", 15, 4, sound=False); film("round", "640x640", 30, 5); film("drip", "426x240", 25, 20)
    if not os.path.exists(folder + "/films/ball.gif"): subprocess.run([*FF, "-f", "lavfi", "-i", "color=white:s=480x270:r=12", "-t", "3", "-vf", "geq=lum='if(lt(hypot(X-240-160*sin(N/6),Y-135-80*cos(N/6)),36),30,if(gt(abs(X-240),236)+gt(abs(Y-135),131),0,255))':cb=128:cr=128", folder + "/films/ball.gif"], check=True)
    with open(folder + "/films/words.vtt", "w") as f: f.write("WEBVTT\n\n" + "".join("00:%02d.000 --> 00:%02d.500\n<b>Line %d</b> of what is said.\n\n" % (i * 2, i * 2 + 1, i + 1) for i in range(10)))
    return films


def number(rows, w, high):
    """The number of the picture that these rows show (whole bytes, 1 is black), or None: it cannot be read."""
    cell, one = w / (2 * BITS + 2), int.from_bytes(b"".join(rows), "big"); each = len(rows[0]) * 8; dark = []
    for i in range(2 * BITS + 2):
        a, b = round(i * cell + cell * .25), round((i + 1) * cell - cell * .25); mask = (1 << b - a) - 1; n = 0
        for y in range(round(high * .25), round(high * .75)): n += (int.from_bytes(rows[y], "big") >> each - b & mask).bit_count()
        dark.append(n)
    if abs(dark[0] - dark[1]) < .3 * max(dark[:2]): return None
    way, n = dark[0] > dark[1], 0
    for i in reversed(range(BITS)): n |= ((dark[2 * i + 2] > dark[2 * i + 3]) == way ^ (n >> i + 1 & 1)) << i
    return n


FEEDS = """<script>const feeds = async (v, name, live) => { const m = new MediaSource(); v.src = URL.createObjectURL(m); await new Promise(d => m.onsourceopen = d);
  const s = m.addSourceBuffer('video/mp4; codecs="avc1.%s,mp4a.40.2"'), all = await (await fetch('films/' + name + '.mp4')).arrayBuffer(), done = () => new Promise(d => s.onupdateend = d); if (live) m.duration = Infinity;
  for (let round = 0; live || !round; round++) { s.timestampOffset = round * 20; for (let i = 0; i < all.byteLength; i += 400000) { s.appendBuffer(all.slice(i, i + 400000)); await done(); await new Promise(d => setTimeout(d, live ? 300 : 20)); } if (live) { while (s.buffered.length && s.buffered.end(s.buffered.length - 1) > v.currentTime + 30) await new Promise(d => setTimeout(d, 500)); } }
  m.endOfStream(); };</script>"""
WIDE = "width:100%;display:block;background:#000"
def words(n=20): return paragraphs(n)
def player(src, more="autoplay playsinline", style=WIDE): return "<video id=v src='films/%s.mp4' style='%s' %s></video>" % (src, style, more)


def moving():
    """name, style of the body, inside."""
    yield "film-plain", "", "<h2>A film</h2>" + player("wide") + words()
    yield "film-noise", "", "<h2>Never twice the same</h2>" + player("noise", "autoplay playsinline loop") + words()
    yield "film-beeps", "", "<h2>A beep each second</h2>" + player("beeps") + words()
    yield "film-waits", "", "<h2>It waits for a tap</h2>" + player("wide", "playsinline onclick='v.play()'") + words()
    yield "film-pieces", "", "<h2>It comes piece by piece</h2><video id=v autoplay playsinline style='%s'></video>%s%s<script>feeds(v,'wide-pieces')</script>" % (WIDE, words(), FEEDS % "640020")
    yield "film-live", "", "<h2>It has no end</h2><video id=v autoplay playsinline style='%s'></video>%s%s<script>feeds(v,'wide-pieces',true)</script>" % (WIDE, words(), FEEDS % "640020")
    yield "film-elsewhere", "", "<h2>From another site</h2><video id=v src='http://localhost:PORT/films/wide.mp4' autoplay playsinline style='%s'></video>%s" % (WIDE, words())
    yield "film-frame", "", "<h2>In a frame</h2>%s<iframe src='only-film.html' allow='autoplay; fullscreen' style='width:100%%;height:320px;border:0'></iframe>%s" % (words(1), words())
    yield "film-frame-elsewhere", "", "<h2>In a frame of another site</h2>%s<iframe src='http://localhost:PORT/only-film.html' allow='autoplay; fullscreen' style='width:100%%;height:320px;border:0'></iframe>%s" % (words(1), words())
    yield "film-shadow", "", "<h2>In a shadow tree</h2><div id=host></div>%s<script>host.attachShadow({mode:'open'}).innerHTML=`%s`</script>" % (words(), player("wide"))
    yield "film-buttons", "", "<h2>With its own buttons</h2><div id=p style='position:relative'>%s<div id=shade style='position:absolute;inset:0;background:linear-gradient(#000a,#0000 40%%,#000a)'></div><div id=bar style='position:absolute;left:0;right:0;bottom:0;height:44px;background:#222c;color:#fff'><button id=b onclick='v.paused?v.play():v.pause()' style='height:44px;width:60px'>II</button> 0:00</div></div>%s<script>let t;const s=()=>{bar.style.opacity=shade.style.opacity=1;clearTimeout(t);t=setTimeout(()=>{if(!v.paused)bar.style.opacity=shade.style.opacity=0},3000)};v.onplay=v.onpause=p.onpointerdown=s;s()</script>" % (player("wide"), words())
    yield "film-skip", "", "<h2>With something to press</h2><div style='position:relative'>%s<button id=skip onclick='document.title=\"skipped\";this.remove()' style='position:absolute;right:20px;bottom:30px;width:110px;height:44px;background:#fff;border:2px solid #000'>Skip</button></div>%s" % (player("wide"), words())
    yield "film-upright", "margin:0;padding:0", "<div style='height:100vh;background:#000'>%s</div>%s" % (player("upright", "autoplay playsinline loop", "width:100%;height:100%;object-fit:contain;display:block"), words())
    yield "film-cover", "margin:0;padding:0", "<div style='height:100vh;background:#000'>%s</div>%s" % (player("wide", "autoplay playsinline", "width:100%;height:100%;object-fit:cover;display:block"), words())
    yield "film-round", "", "<h2>It goes round</h2>" + player("round", "autoplay playsinline loop", "width:70%;margin:auto;display:block") + words()
    yield "film-silent", "", "<h2>It has no sound</h2>" + player("silent") + words()
    yield "film-words", "", "<h2>With words</h2><video id=v src='films/wide.mp4' autoplay playsinline style='%s'><track kind=captions srclang=en src='films/words.vtt'></video>%s" % (WIDE, words())
    yield "film-full", "", "<h2>In full screen</h2><div id=p>%s</div><button id=f onclick='p.requestFullscreen()' style='height:44px'>Larger</button>%s" % (player("wide"), words())
    yield "film-bar", "padding-top:74px", "<header style='position:fixed;left:0;right:0;top:0;height:56px;background:#fff;border-bottom:1px solid #ccc;z-index:5'>A bar that stays</header><h2>Under a bar</h2>" + player("wide") + words()
    yield "film-corner", "", "<h2>It stays in the corner</h2>%s<div style='position:fixed;right:10px;bottom:10px;width:300px;z-index:4;border:1px solid #000'>%s</div>" % (words(30), player("wide"))
    yield "film-two", "", "<h2>Two films</h2>" + player("wide") + words(1) + "<video id=u src='films/other.mp4' playsinline style='%s' onclick='u.play()'></video>" % WIDE + words()
    yield "film-ad", "", "<h2>Something else comes first</h2>" + player("ad") + words() + "<script>v.onended=()=>{v.onended=null;v.src='films/wide.mp4';v.play()}</script>"
    yield "film-said", "", "<h2>Words that the page has not</h2>" + player("ad") + words() + "<script>v.onended=()=>{v.onended=null;v.src='films/long.mp4';v.play()}</script>"
    yield "film-grows", "", "<h2>Something comes in above</h2><div id=top></div>" + player("wide") + words() + "<script>setTimeout(()=>{top_=document.getElementById('top');top_.innerHTML='<p style=\"height:101px\">It has come later.</p>'},3000)</script>"
    yield "film-away", "", "<h2>He scrolls it away</h2>" + player("wide", "autoplay playsinline loop") + words(60)
    yield "film-goes", "", "<h2>It is taken away</h2>" + player("wide") + words() + "<script>setTimeout(()=>v.remove(),3500)</script>"
    yield "film-insists", "", "<h2>A page that sets its film going again and again</h2>" + player("wide") + "<p><button id=b onclick='v.play()'>Play</button></p>" + words() + "<script>v.onpause=()=>{globalThis.pauses=(globalThis.pauses||0)+1;pauses%3?v.play():setTimeout(()=>v.play(),300)}</script>"
    yield "film-shorts", "margin:0;padding:0", "<style>html{scroll-snap-type:y mandatory}section{height:100vh;scroll-snap-align:start;position:relative;background:#000}video{width:100%%;height:100%%;object-fit:contain;display:block}p{position:absolute;left:16px;bottom:10px;color:#fff;margin:0}</style>%s<script>const o=new IntersectionObserver(all=>all.forEach(e=>{const v=e.target;if(e.isIntersecting){v.currentTime=0;v.play()}else v.pause()}),{threshold:.6});document.querySelectorAll('video').forEach(v=>o.observe(v))</script>" % "".join("<section><video src='films/%s.mp4' playsinline loop></video><p>Short film %d</p></section>" % (f, i + 1) for i, f in enumerate(("upright", "round", "at24", "wide")))
    yield "film-stops", "", "<h2>It stops by itself</h2>" + player("wide") + words() + "<script>v.ontimeupdate=()=>{if(v.currentTime>2){v.ontimeupdate=null;v.pause()}}</script>"
    yield "film-slow", "", "<h2>It comes slowly</h2>" + player("drip", "playsinline").replace("films/drip", "drip/drip") + words() + "<script>v.play()</script>"
    yield "film-black", "background:#0f0f0f;color:#eee", "<h2>On a dark page</h2>" + player("wide") + words()
    for rate in (5, 24, 50, 60): yield "film-at%d" % rate, "", "<h2>%d pictures a second</h2>" % rate + player("at%d" % rate, "autoplay playsinline loop") + words()


def tube():
    """Three pages as a large site of films has them for a telephone: a start page (a head that hides when he goes down and comes back when he goes up, a bar at the bottom, tall pictures), the page of a film (first an advertisement, then the film, a list under it), and short films on a blurred ground."""
    names = "spring tetons earth pearl walk".split(); photo = lambda n, style: "<img src='photos/%s.jpg' loading=lazy style='%s;object-fit:cover;display:block'>" % (n, style)
    bar = "<nav style='position:fixed;left:0;right:0;bottom:0;height:48px;background:#fff;border-top:1px solid #ddd;display:flex;justify-content:space-around;align-items:center;z-index:9'><a href='tube.html'>Home</a><a href='tube-short.html'>Shorts</a><span>You</span></nav>"
    head = "<header id=head style='position:fixed;left:0;right:0;top:0;background:#fff;z-index:9;transition:transform .2s'><div style='height:44px;padding:10px;box-sizing:border-box'><b>Tube</b></div><div style='height:44px;overflow:hidden;white-space:nowrap'>%s</div></header>" % "".join("<button style='margin:4px 6px;height:32px;border-radius:8px'>%s</button>" % w for w in ("All", "Podcasts", "Gaming", "Music", "Pencils"))
    hides = "<script>let was=0;addEventListener('scroll',()=>{const y=scrollY;if(y>was+4&&y>100)head.style.transform='translateY(-100%)';else if(y<was-4)head.style.transform='';was=y},{passive:true})</script>"
    card = lambda i: "<a href='tube-watch.html' style='display:block;color:#000;text-decoration:none;margin-bottom:14px'>%s<div style='padding:8px'><b>Film %d and what happens in it</b><br><small>Somebody, %d thousand views</small></div></a>" % (photo(names[i % 5], "width:100%;aspect-ratio:16/9"), i, i * 7)
    short = lambda i: "<a href='tube-short.html'>%s</a>" % photo(names[(i + 2) % 5], "width:100%;aspect-ratio:9/16;border-radius:10px"); grid = lambda k: "<h3 style='margin:8px'>Shorts</h3><div style='display:grid;grid-template-columns:1fr 1fr;gap:6px;padding:6px'>%s</div>" % "".join(short(k + i) for i in range(4))
    yield "tube", "margin:0;padding:88px 0 48px", head + "".join(card(i) + (grid(i) if i % 5 == 1 else "") for i in range(20)) + bar + hides
    lively = "<style>.late{background:linear-gradient(90deg,#ddd,#f4f4f4,#ddd);background-size:200% 100%;animation:s 1s linear infinite;aspect-ratio:16/9}@keyframes s{to{background-position:-200% 0}}.late img{opacity:0;transition:opacity .6s;width:100%;height:100%;object-fit:cover}.late img.in{opacity:1}#pre{position:absolute;left:0;width:100%;aspect-ratio:16/9;z-index:2;pointer-events:none;display:none}</style><video id=pre src='films/long.mp4' muted playsinline></video><script>addEventListener('load',()=>{document.querySelectorAll('.late img').forEach((i,k)=>setTimeout(()=>{i.src=i.dataset.src;i.onload=()=>i.classList.add('in')},300+k*250));document.querySelectorAll('.tall').forEach((d,k)=>setTimeout(()=>{d.style.height='90px';d.textContent='More about this film came late'},900+k*400));const see=()=>{const c=[...document.querySelectorAll('.card')].find(c=>c.getBoundingClientRect().top>60);if(!c)return;pre.style.top=c.getBoundingClientRect().top+scrollY+'px';pre.style.display='block';pre.play().catch(()=>0)};let t=0;addEventListener('scroll',()=>{clearTimeout(t);t=setTimeout(see,500)},{passive:true});setTimeout(see,1500);pre.onpause=()=>setTimeout(()=>pre.play().catch(()=>0),700)})</script>"
    late = lambda i: "<a class=card href='tube-watch.html' style='display:block;color:#000;text-decoration:none;margin-bottom:14px'><div class=late><img data-src='photos/%s.jpg'></div><div style='padding:8px'><b>Film %d and what happens in it</b><br><small>Somebody, %d thousand views</small><div class=tall></div></div></a>" % (names[i % 5], i, i * 7)
    yield "tube-lively", "margin:0;padding:88px 0 48px", lively + head + "".join(late(i) for i in range(16)) + bar + hides      # pictures and lines that come late, something that shimmers until then, and a preview without sound that the page starts by itself over a card, and again when it is stopped
    yield "tube-moves", "margin:0;padding:88px 0 48px", head + "<style>@keyframes g{50%%{transform:translateX(60px)}}.b{width:40px;height:40px;background:#000;animation:g 1s linear infinite}</style><div style='display:grid;grid-template-columns:1fr 1fr;gap:6px;padding:6px'>%s</div><img src='films/ball.gif' style='width:50%%'><div class=b></div>" % "".join("<a href='tube-short.html'><video src='films/%s.mp4' muted loop autoplay playsinline style='width:100%%;aspect-ratio:9/16;object-fit:cover;display:block'></video><b>Short %d</b></a>" % (f, i) for i, f in enumerate(("upright", "round", "at24", "upright", "wide", "round"))) + "<p id=count style='padding:8px'>0</p><script>let n=0;setInterval(()=>count.textContent=++n+' people read this',3000)</script>" + "".join(card(i) for i in range(6)) + bar + hides      # six previews that go round, a picture that moves, a box that slides: all stand. The words below them change, and that has to be seen
    yield "tube-watch", "margin:0;padding:0 0 20px", "<header style='position:sticky;top:0;height:44px;background:#fff;z-index:3'><a href='tube.html'>Tube</a></header><div id=box style='position:relative;background:#000;aspect-ratio:16/9'><video id=v src='films/ad.mp4' autoplay playsinline style='width:100%%;height:100%%'></video><button id=skip style='position:absolute;right:8px;bottom:30px;height:36px' onclick='on()'>Skip</button></div><h3 id=title style='margin:8px'>What happened to the library?</h3>%s<script>const on=()=>{v.onended=null;skip.remove();v.src='films/long.mp4';v.play()};v.onended=on</script>" % "".join(card(i) for i in range(12))
    yield "tube-late", "margin:0;padding:0 0 20px", "<header style='height:44px'>Tube</header><div style='background:#000;aspect-ratio:16/9'><video id=v autoplay playsinline style='width:100%%;height:100%%'></video></div><h3 style='margin:8px'>What happened to the library?</h3>%s<script>setTimeout(()=>v.src='films/long.mp4',2500)</script>" % "".join(card(i) for i in range(12))      # its film comes late
    yield "tube-reel", "margin:0;padding:0;background:#000", """<style>#all{position:fixed;inset:0;overflow:hidden;background:#000;color:#fff}#dim{position:absolute;left:-10%%;top:-10%%;width:120%%;height:120%%;object-fit:cover;filter:blur(24px)}#slot{position:absolute;inset:0;overflow:hidden}
      #slot video{position:absolute;left:0;top:0;width:100%%;height:100%%;object-fit:cover}.shade{position:absolute;inset:0;background:linear-gradient(#0008,#0000 30%%,#0000 60%%,#000b);pointer-events:none}#layer{position:absolute;inset:0}
      #side{position:absolute;right:8px;bottom:110px;display:grid;gap:18px;justify-items:center}#side button{background:none;border:0;color:#fff;font:500 12px sans-serif;display:grid;justify-items:center;gap:3px;width:52px;cursor:pointer}#side svg{width:30px;height:30px;fill:#fff}
      #meta{position:absolute;left:12px;right:76px;bottom:14px;font:14px/20px sans-serif}#meta b{margin-right:10px}#meta button{border-radius:16px;border:0;background:#fff;color:#000;height:30px;padding:0 14px}
      #sheet{position:fixed;left:0;right:0;bottom:0;height:72vh;background:#fff;color:#000;border-radius:14px 14px 0 0;transform:translateY(100%%);transition:transform .25s;display:flex;flex-direction:column;visibility:hidden}#sheet.in{transform:none;visibility:visible}#list{overflow-y:auto;flex:1;padding:0 12px}#list p{margin:14px 0}</style>
      <div id=all><img id=dim src='photos/earth.jpg'><div id=slot><video id=v playsinline loop autoplay></video></div><div class=shade></div><div id=layer onclick='v.paused?v.play():v.pause()'></div>
      <div id=side>%s</div><div id=meta><b>@somebody</b><button onclick="document.title='subscribed'">Subscribe</button><div id=title></div></div></div>
      <div id=sheet><header style='display:flex;justify-content:space-between;padding:12px'><b>Comments</b><button id=shut aria-label=Close onclick="sheet.className=''">Close</button></header><div id=list>%s</div></div>
      <script>const all=[['upright','The first one, and what happens in it when nobody looks'],['round','The second one'],['at24','The third'],['upright','The fourth']];let i=0;const go=n=>{i=Math.max(0,Math.min(all.length-1,n));sheet.className='';v.src='films/'+all[i][0]+'.mp4';title.textContent=all[i][1];document.title='reel '+i;v.play()};
      addEventListener('keydown',e=>{if(e.key==='ArrowDown')go(i+1);if(e.key==='ArrowUp')go(i-1)});go(0)</script>""" % ("".join("<button aria-label='%s' onclick=\"%s\"><svg viewBox='0 0 24 24'><path d='%s'/></svg><span>%s</span></button>" % b for b in (("Like", "document.title='liked'", "M12 21 3 12l3-8 6 4 6-4 3 8z", "12K"), ("Comments", "sheet.className='in'", "M3 4h18v13H9l-6 4z", "345"), ("Share", "document.title='shared'", "M14 4l8 7-8 7v-4C8 14 4 16 2 20c0-7 5-11 12-12z", "Share"), ("Remix", "1", "M4 4h16v4H4zM4 12h16v4H4z", "Remix"))), "".join("<p><b>@reader%d</b><br>%s</p>" % (i, "What I think about it, in a line or two, and why it matters here. " * (1 + i % 3)) for i in range(40)))      # as a site of short films builds one: nothing scrolls, the film fills and is cut, signs and words lie over it, keys bring the next one, words of others come in a sheet
    yield "tube-short", "margin:0;padding:0", "<style>html{scroll-snap-type:y mandatory}section{height:100vh;scroll-snap-align:start;position:relative;overflow:hidden;background:#111}section>img{position:absolute;width:100%%;height:100%%;object-fit:cover;filter:blur(30px)}video{position:absolute;left:0;top:0;width:78%%;height:100%%;object-fit:contain}aside{position:absolute;right:8px;bottom:60px;color:#fff;display:grid;gap:26px}p{position:absolute;left:12px;bottom:6px;color:#fff;margin:0}</style>%s<script>const o=new IntersectionObserver(all=>all.forEach(e=>{const v=e.target;if(e.isIntersecting){v.currentTime=0;v.play()}else v.pause()}),{threshold:.6});document.querySelectorAll('video').forEach(v=>o.observe(v))</script>" % "".join("<section><img src='photos/%s.jpg'><video src='films/%s.mp4' playsinline loop></video><aside><span>Like</span><span>Share</span></aside><p>Short film %d</p></section>" % (names[i % 5], f, i) for i, f in enumerate(("upright", "round", "at24", "upright", "wide")))


def restless():
    """What moves by itself and is no film (SITUATIONS.md, 13 and 51 to 53)."""
    turns = "<style>@keyframes t{to{transform:rotate(360deg)}}.t{animation:t 1s linear infinite}</style>"
    yield "moves-gif", "", "<h2>A picture that moves</h2><img id=g src='films/ball.gif' style='width:80%%;margin:auto'>%s" % words()
    yield "moves-canvas", "", "<h2>A drawing that moves</h2><canvas id=c width=900 height=500 style='width:100%%'></canvas>%s<script>const x=c.getContext('2d');let t=0;(function f(){t++;x.fillStyle='#fff';x.fillRect(0,0,900,500);x.fillStyle='#236';x.beginPath();x.arc(450+300*Math.sin(t/30),250+150*Math.cos(t/23),60,0,7);x.fill();x.strokeRect(2,2,896,496);requestAnimationFrame(f)})()</script>" % words()
    yield "moves-boxes", "", "%s<h2>Boxes that move</h2><div id=d style='height:300px;background:#eee;border:1px solid #888;overflow:hidden;position:relative'><div class=t style='position:absolute;left:130px;top:30px;width:240px;height:240px;background:conic-gradient(#000,#fff,#000)'></div></div>%s" % (turns, words())
    yield "moves-decoration", "", "<h2>A film that decorates</h2>" + player("small", "autoplay playsinline loop muted") + words()
    yield "moves-words", "", "<style>@keyframes w{from{transform:translateX(0)}to{transform:translateX(-50%%)}}</style><h2>Words that run</h2><div style='overflow:hidden;height:240px;white-space:nowrap;font-size:50px;line-height:80px'><div style='display:inline-block;animation:w 20s linear infinite'>%s</div></div>%s" % ("<br>".join(text(80) for _ in range(3)), words())
    yield "moves-wheel", "", "%s<h2>A wheel that turns</h2><div class=t style='width:48px;height:48px;border-radius:50%%;border:5px solid #ccc;border-top-color:#333;margin:20px auto'></div>%s" % (turns, words())
    yield "moves-counter", "", "<h2>A counter</h2><p>So many seconds: <b id=n>0</b></p>%s<script>let i=0;setInterval(()=>n.textContent=++i,1000)</script>" % words()
    yield "moves-advert", "", "<h2>An advertisement</h2><div id=a style='height:180px;border:1px solid #888;font-size:30px;line-height:180px;text-align:center'>Buy one</div>%s<script>let i=0;setInterval(()=>{i++;a.textContent=['Buy one','Buy two','Buy none'][i%%3];a.style.background=['#fff','#ddd','#333'][i%%3];a.style.color=i%%3>1?'#fff':'#000'},5000)</script>" % words()
    yield "moves-two", "", "<h2>Two pictures that move</h2><img src='films/ball.gif' style='width:55%%'><p>Between them.</p><img src='films/ball.gif?2' style='width:80%%'>%s" % words()


def write(folder):
    names = []
    for name, style, body in (*moving(), *restless()):
        with open("%s/%s.html" % (folder, name), "w") as f: f.write(pages.FRAME % (name, style, body))
        names.append(name)
    for name, style, body in tube():
        with open("%s/%s.html" % (folder, name), "w") as f: f.write(pages.FRAME % (name, style, body))
    with open(folder + "/only-film.html", "w") as f: f.write(pages.FRAME % ("only-film", "margin:0;padding:0", player("wide")))
    return names
