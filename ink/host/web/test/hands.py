"""Pages for what he does with words, fields and two fingers. PORT is that of the server; localhost and 127.0.0.1 are two sites to Chrome."""
from pages import FRAME, paragraphs, text
from website import numbered

WORDS = """<h1 id=head>Marking words</h1>
<p id=one>Ink moves the paper while the computer paints, and a finger that rests on one word marks it at once, long before the next line has begun to matter to anybody who reads along here.</p>
<p id=two>The second paragraph has a <a id=link href='long.html?from=here'>link that goes elsewhere</a> and a <span><b>w</b>onder</span>ful piece, too.</p>
<div style='column-count:2;column-gap:30px;font-size:15px' id=cols><p style='margin:0'>Column words start here and run down the left side until the browser has had enough of them. Then they go on to the right, where the harbour lies and the boats wait.</p></div>
<div style='display:flex;gap:24px;margin:16px 0'><div id=left style='flex:1'>Left box with some words.</div><div id=right style='flex:1'>Right box with others.</div></div>
<table id=table border=1 cellpadding=6><tr><td>Bread</td><td>two euros</td></tr><tr><td>Butter</td><td>three euros</td></tr></table>
<p id=arabic dir=rtl lang=ar>\u0627\u0644\u0642\u0627\u0631\u0628 \u0627\u0644\u0635\u063a\u064a\u0631 \u064a\u0646\u062a\u0638\u0631 \u0641\u064a \u0627\u0644\u0645\u064a\u0646\u0627\u0621</p>
<p id=chinese lang=zh>\u5c0f\u8239\u5728\u6e2f\u53e3\u7b49\u5f85\u98ce</p><p id=hindi lang=hi>\u0928\u093e\u0935 \u092c\u0902\u0926\u0930\u0917\u093e\u0939 \u092e\u0947\u0902 \u0939\u0948</p>
<pre id=code><span style='user-select:none;color:#888'>1  </span>if wind:
<span style='user-select:none;color:#888'>2  </span>    sail(4)</pre>
<p style='position:absolute;width:1px;height:1px;overflow:hidden'>Only for listeners</p><p style='display:none'>Never seen</p><p style='visibility:hidden;margin:0;height:4px'>Hidden, too</p>
<div id=shade></div><script>shade.attachShadow({mode:'open'}).innerHTML='<p id=dark>Shadow trees hold words as well.</p>'</script>
<iframe id=same src='inside.html' style='width:100%;height:70px;border:1px solid #999'></iframe>
<iframe id=stranger src='http://localhost:PORT/inside.html' style='width:100%;height:70px;border:1px solid #999'></iframe>
<p><a id=picture href='long.html'><img src='photos/spring.jpg' style='width:120px;height:80px'></a></p>
<script>window.noticed=0;document.addEventListener('selectionchange',()=>noticed++);document.addEventListener('focusin',()=>noticed++)</script>"""

FIELDS = """<p id=above>Some words above the fields.</p>
<input id=line value='The wind is fair today' style='FONT;width:90%'><br><br><input id=mail type=email value='a@b.example' style='FONT;width:60%'> <input id=number inputmode=numeric size=6 style='FONT'><br><br>
<input id=secret type=password style='FONT;width:60%'><br><br><input id=empty placeholder='Nothing yet' style='FONT;width:60%'><br><br>
<textarea id=large rows=5 style='FONT;width:90%'>First line
A second line that is so long that it has to go on in the next one, whatever the browser thinks of it.

After an empty one</textarea><br><br>
<div id=rich contenteditable style='FONT;border:1px solid #888;padding:8px;min-height:60px'><p style='margin:0'>Rich <b>words</b> here</p></div><br>
<label><button id=opens onclick='empty.focus()'>Write something</button></label>
<input id=code maxlength=1 size=1 style='FONT' oninput='next.focus()'><input id=next maxlength=1 size=1 style='FONT'>
<form onsubmit='event.preventDefault();sent.textContent="Sent: "+send.value;send.value=""'><input id=send style='FONT;width:60%'></form><p id=sent>Not sent</p>
<input id=phone style='FONT;width:60%' oninput='this.value=this.value.replace(/\\D/g,"").replace(/(\\d{3})(?=\\d)/g,"$1 ")'><br><br>
<iframe id=stranger src='http://localhost:PORT/asked.html' style='width:100%;height:90px;border:1px solid #999'></iframe>
<script>window.keys=[];addEventListener('keydown',e=>e.metaKey||keys.push(e.key),true)</script>""".replace("FONT", "font:20px Helvetica;padding:6px")

STORY = """<header style='position:sticky;top:0;background:#fff;border-bottom:1px solid #ccc;padding:12px 18px'><a href='/'>The Paper</a> <a href='/a'>World</a> <a href='/b'>Sport</a> <button>Sign in</button></header>
<main style='padding:0 18px'><div style='font-size:34px;font-weight:700;margin:20px 0'>Boats &amp; nets: a &lt;quiet&gt; morning</div><button>Share</button>
<div>%s</div><div style='margin:14px 0'>A second paragraph in a plain box, with <b>bold</b>, <i>slanted</i>, <a href='long.html'>a link</a>, H<sub>2</sub>O and <code>x = 1</code>. It is long enough to be read as one.</div>
<div style='font-size:24px;font-weight:600'>The first part</div><p>%s</p><figure style='margin:0'><img loading=lazy src='photos/tetons.jpg' style='width:100%%'><figcaption>Mountains, far away.</figcaption></figure>
<ol><li>Bread</li><li>Butter</li></ol><ul style='list-style:disc'><li>Nets</li><li>Ropes and <b>knots</b></li></ul><table><tr><td>Boat</td><td>Time</td></tr><tr><td>Anna</td><td>6:30</td></tr></table><pre>if wind:
    sail(4)</pre><div style='font-size:24px;font-weight:600'>The second part</div><p>%s</p><img src='photos/walk.jpg' style='width:100%%;height:1500px;object-fit:cover'><p>%s</p>
<div><b>More from us</b><ul><li><a href='/1'>Ten boats that changed the harbour for ever</a></li><li><a href='/2'>Why the ferry is late again this week</a></li></ul></div></main>
<footer style='padding:18px;font-size:12px'><a href='/i'>Imprint</a> <a href='/p'>Privacy</a></footer>""" % (text(70, 3), text(60, 5), text(60, 8), text(60, 9))
PAGES = {
    "words": ("", WORDS + numbered(30)),
    "words-bar": ("padding-top:74px", "<header id=bar style='position:fixed;left:0;right:0;top:0;height:56px;line-height:56px;padding:0 18px;background:#fff;border-bottom:1px solid #ccc'>Harbour news today</header>" + numbered(40)),
    "inside": ("margin:6px;padding:0", "<p id=inner style='margin:0'>Inside the frame stand words, too.</p>"),
    "asked": ("margin:6px;padding:0", "<input id=inner type=password style='font:20px Helvetica'>"),
    "fields": ("", FIELDS + numbered(8)),
    "starts-inside": ("", "<p>Sign in</p><input id=who autocomplete=username autofocus style='font:20px Helvetica;width:80%'>" + numbered(3)),
    "check": ("", "<p>One moment, please.</p><script>setTimeout(()=>location.href='long.html',600)</script>"),
    "check-tap": ("", "<p>Are you a person?</p><button onclick=\"setTimeout(()=>location.href='long.html',300)\">Yes</button>"),
    "pushes": ("", "<p>This page adds to the history by itself.</p><script>history.pushState({},'','?more')</script>" + numbered(20)),
    "reads": ("padding-top:80px", "<header style='position:fixed;left:0;right:0;top:0;height:50px;background:#fff;border-bottom:1px solid #ccc'>A long story<i id=far style='position:absolute;left:0;bottom:0;height:4px;width:0;background:#d33'></i></header>" + numbered(60) + "<script>addEventListener('scroll',()=>{far.style.width=scrollY/(document.documentElement.scrollHeight-innerHeight)*100+'%'})</script>"),
    "reads-alone": ("", "<i id=far style='position:fixed;left:0;right:0;top:0;height:6px;background:linear-gradient(90deg,#36c,#c3f);transform-origin:0 0;transform:scaleX(0)'></i>" + numbered(60) + "<script>addEventListener('scroll',()=>{far.style.transform='scaleX('+scrollY/(document.documentElement.scrollHeight-innerHeight)+')'})</script>"),
    "reads-by-style": ("", "<style>@keyframes far{from{width:0}to{width:100%}}#far{position:fixed;left:0;top:0;height:5px;background:#080;animation:far linear;animation-timeline:scroll(root)}</style><i id=far></i>" + numbered(60)),
    "advert": ("", numbered(2) + "<div id=ad style='height:100px;background:#fde;padding:10px'>Buy 0</div>" + numbered(20) + "<script>let n=0;setInterval(()=>{n++;ad.textContent='Buy '+n;ad.style.background=n%2?'#235':'#fde';ad.style.color=n%2?'#fff':'#000'},2000)</script>"),
    "counter": ("", numbered(2) + "<b id=now style='font-size:30px'>0</b>" + numbered(20) + "<script>let n=0;setInterval(()=>now.textContent=++n,1000)</script>"),
    "ball": ("", numbered(1) + "<img src='photos/ball.gif' style='width:90%'>" + numbered(20)),
    "messages": ("", "<div id=all>" + numbered(20, 25) + "</div><script>let n=0;scrollTo(0,1e9);setInterval(()=>{const low=scrollY+innerHeight>document.documentElement.scrollHeight-40;const p=document.createElement('p');p.textContent='Message '+(++n)+' has come just now.';all.append(p);if(low)scrollTo(0,1e9)},1700)</script>"),
    "reloads": ("", numbered(30) + "<script>setTimeout(()=>location.reload(),2500)</script>"),
    "story": ("padding:0", STORY), "pictures": ("", "<h2>Pictures</h2>" + "".join("<a href='#%d'><img src='photos/%s.jpg' style='width:45%%'></a>" % (i, n) for i, n in enumerate(("spring", "earth", "walk", "pearl")))),
    "dialogs": ("", "<p><button onclick=\"if(!confirm('Really?')&&prompt('Your name?')===null)document.title='answered'\">Ask</button></p>"), "script": ("", "<p><button onclick='for(;;);'>Work</button></p>" + paragraphs(9)),
    "pops": ("", "<p><button onclick=\"open('table.html','_blank','width=300,height=300')\">Sign in</button></p><script>setTimeout(()=>open('long.html'),300);addEventListener('load',()=>open('long.html'))</script>" + paragraphs(5)),
    "comes": ("", numbered(6) + "<div id=a></div>" + numbered(45) + "<div id=b></div>" + numbered(30)),
    "poster": ("", numbered(12) + "<div style='position:relative;height:700px'><div style='position:absolute;inset:0;clip-path:inset(0)'><div style='position:fixed;inset:0;background:#234;color:#fff'><h1 style='margin:220px 40px 20px'>Buy a boat</h1><button style='margin:40px;padding:20px'>Now</button></div></div></div>" + numbered(40)),
    "over-a-photo": ("padding:0", "<img src='photos/earth.jpg' style='width:100%;height:900px;object-fit:cover'><div style='position:fixed;left:0;right:0;bottom:0;height:200px;padding:20px;box-sizing:border-box;background:#d6dbe0;color:#333'><b>We ask first</b><p>" + text(20) + "</p></div>" + numbered(20)),
    "leads": ("", "<h2>A page with a way out</h2><p><a href='long.html'>Onwards</a> goes elsewhere.</p>" + numbered(5)),
    "rounds": ("", numbered(40) + "<button style='position:fixed;right:16px;bottom:20px;width:60px;height:60px;border-radius:50%;background:#2563eb;color:#fff;border:0;font-size:26px'>?</button><div style='position:fixed;left:16px;bottom:20px;width:60px;height:60px;border-radius:50%;overflow:hidden'><div style='background:#fff;height:60px;font:26px/60px serif;text-align:center'>+</div></div>"
               "<div style='position:fixed;left:150px;bottom:20px;width:160px;height:44px;border-radius:22px;background:#111;color:#fff;text-align:center;line-height:44px'>Open the app</div>"),
    "choose": ("", "<p>Pick a harbour: <select id=s onchange='document.title=this.value'>" + "".join("<option>Harbour %d</option>" % i for i in range(120)) + "</select></p><p><input type=file id=f></p>" + paragraphs(1)),
    "rows-of-links": ("", "".join("<p><a href='#%d' onclick='document.title=this.textContent'>Link %d</a> %s</p>" % (i, i, text(12, i)) for i in range(90))),
    "talk": ("margin:0;padding:0;height:100vh;display:flex;flex-direction:column", "<div id=list style='flex:1;overflow-y:auto;padding:0 18px'>" + numbered(20, 30) + "</div><footer style='padding:14px;border-top:1px solid #ccc'><div id=write contenteditable style='border:1px solid #888;border-radius:18px;padding:10px;font:18px Helvetica;max-height:120px;overflow:auto'></div></footer>"
             "<script>write.addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();const p=document.createElement('p');p.textContent=write.textContent;list.append(p);write.textContent='';list.scrollTop=1e6}})</script>"),
}
def make(folder):
    for name, (style, body) in PAGES.items(): open("%s/%s.html" % (folder, name), "w").write(FRAME % (name, style, body))
    s = open(folder + "/story.html").read().replace("<!doctype html>", "<!doctype html><html lang=en-GB>").replace("<title>story</title>", "<title>Boats &amp; nets: a &lt;quiet&gt; morning | The Paper</title>"); open(folder + "/story.html", "w").write(s)
    open(folder + "/forbids.html", "w").write((FRAME % ("forbids", "", numbered(20))).replace("content='width=device-width'", "content='width=device-width,maximum-scale=1,user-scalable=no'"))
