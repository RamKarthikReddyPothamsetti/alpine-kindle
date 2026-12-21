// YouTube on paper (his, 21 Dec 2026). Runs beside page.js, in the same closed world; page.js calls keep() before each look.
//   Every player: no shadow over the picture; its signs and times are white with a black rim, so they can be read on any film.
//   Shorts: the film first and whole, nothing lies on it; who made it, like, comments and share stand beside it; the play head and the title are below.
globalThis.alpineTube ??= (() => {
  if (self !== top || !/(^|\.)youtube\.com$/.test(location.hostname)) return { keep() {}, short: () => false, light: () => false };
  const player = new CSSStyleSheet(), shorts = new CSSStyleSheet(), rim = 'drop-shadow(1px 0 0 #000) drop-shadow(-1px 0 0 #000) drop-shadow(0 1px 0 #000) drop-shadow(0 -1px 0 #000)';
  player.replaceSync(`.YtmCommentRendererTitle { background: none !important; color: inherit !important; }
    html:not([alpine-dim]) :is(#player-container-id, #player) { background: #fff !important; }   /* beside a film that is narrower than the page */
    [alpine-dim] :is(#player-container-id, #player) { background: #0f0f0f !important; }
    /* A thin line between the film and the page under it (his, 21 Dec 2026). It is the player's own edge, so it stands still with the film. */
    html:has(ytm-watch) #player-container-id:not(:fullscreen, :fullscreen *) { border-bottom: 1.5px solid #000 !important; box-sizing: content-box !important; }
    html[alpine-dim]:has(ytm-watch) #player-container-id:not(:fullscreen, :fullscreen *) { border-bottom-color: #fff !important; }
    ytm-related-chip-cloud-renderer.chips-fixed-positioning::before { content: '' !important; display: block !important; position: absolute !important; left: 0 !important; right: 0 !important; top: 0 !important; height: 1.5px !important; background: #000 !important; z-index: 9 !important; }   /* while he scrolls, this row lies right under the film */
    [alpine-dim] ytm-related-chip-cloud-renderer.chips-fixed-positioning::before { background: #fff !important; }
    .watch-below-the-player::before, .watch-below-the-player::after { display: none !important; }   /* the black corners */
    .mobile-topbar-header-background { pointer-events: auto !important; }   /* so that page.js sees that it covers what is under it */
    [alpine-dusk] .mobile-topbar-header-background { background: #fff !important; opacity: 1 !important; }   /* YouTube's bar over a film is black on its light pages too */
    [alpine-dusk] ytm-mobile-topbar-renderer { filter: invert(1) brightness(1.25) !important; background: #000 !important; }   /* its own ground too, turned to white: beside a playlist the one behind it is see-through */
    .ytProgressBarLineProgressBarBackground { background: #555 !important; }
    :is(#movie_player, #player-control-container) :not(video, [style*="url("], [class*=rogress]) { background-image: none !important; box-shadow: none !important; }   /* fades over the film's top and bottom, also those of advertisements */
    :is(#movie_player, #player-control-container) :not([class*=rogress])::before, :is(#movie_player, #player-control-container) :not([class*=rogress])::after { background-image: none !important; box-shadow: none !important; }
    .player-controls-background, .player-controls-background-container, .ytp-gradient-top, .ytp-gradient-bottom, .touch-controls { background: none !important; }
    #player-control-overlay svg, .ytp-chrome-bottom svg { filter: ${rim} !important; overflow: visible !important; }
    #player-control-overlay span, .ytp-time-display { text-shadow: 1px 0 #000, -1px 0 #000, 0 1px #000, 0 -1px #000, 1px 1px #000, -1px -1px #000 !important; }
    /* Full screen on a light page: the ground round the film is white, so signs and words are black with a white rim, and nothing lies behind them. */
    html:not([alpine-dim]) :fullscreen :is(#player-control-overlay svg, .ytp-chrome-bottom svg):not([class*="controls-middle"] svg, [class*="middle-controls"] svg, [class*="play-pause"] svg) { color: #fff !important; filter: invert(1) ${rim.replaceAll('#000', '#fff')} !important; }
    html:not([alpine-dim]) :fullscreen :is(#player-control-overlay, #player-control-container) :is(span, a, div, button) { color: #000 !important; text-shadow: 1px 0 #fff, -1px 0 #fff, 0 1px #fff, 0 -1px #fff !important; }
    :fullscreen :is(.action-menu-engagement-buttons-wrapper, button, yt-button-shape, yt-touch-feedback-shape, .ytSpecTouchFeedbackShapeHost, .ytSpecButtonShapeNextHost) { background: none !important; backdrop-filter: none !important; }
    :fullscreen :is(yt-touch-feedback-shape, .ytSpecTouchFeedbackShapeHost) { display: none !important; }
    #player-control-overlay :is(button, .ytwPlayerTimeDisplayPill, .player-middle-controls-prev-next-visible-area, .player-bottom-controls-fullscreen-icon-visible-area) { background: none !important; backdrop-filter: none !important; }`);
  shorts.replaceSync(`.YtmCommentRendererTitle { background: none !important; color: inherit !important; }   /* the maker's name: white on middle blue, which is black on black here */
    :root { --high: min(100vh - 78px, (100vw - 164px) * 1.7778); --wide: round(down, calc(var(--high) * .5625), 8px); --side: calc(var(--wide) + 26px); --column: calc(100vw - var(--side) - 12px); }
    html, body, ytm-app, #player-container-id, #player-shorts-container, #player-shorts-container :is(.carousel-item, #carousel-items, #carousel-scrollable-wrapper, #carousel-player-slot, #shorts-video, .video-wrapper, #player)
      { background: #fff !important; }
    #player-shorts-container :is(.layer, .touch-controls, .touch-controls *, #movie_player, #gesture-layer) { background: none !important; }
    #player-thumbnail-overlay, #player-cinematics-container, yt-top-bar-view-model, ytm-mobile-topbar-renderer, .ytp-unmute, .ytMwebShortsPlayerControlsHost, .ytSpecTouchFeedbackShapeHost, yt-touch-feedback-shape, yt-light-shape,
      .ytwReelActionBarViewModelHost pivot-button-view-model, .ytReelMetapanelViewModelMetapanelItem:not(:has(.ytReelChannelBarViewModelHost, yt-shorts-video-title-view-model)) { display: none !important; }
    #player-shorts-container video { left: 12px !important; top: 12px !important; width: var(--wide) !important; height: var(--high) !important; object-fit: contain !important; outline: 1.5px solid #000 !important; }
    ytm-reel-player-overlay-renderer, ytm-reel-player-overlay-renderer * { color: #000 !important; text-shadow: none !important; filter: none !important; backdrop-filter: none !important; }
    ytm-reel-player-overlay-renderer path { fill: #000 !important; }
    ytm-reel-player-overlay-renderer button { background: none !important; }
    .ytReelPlayerOverlayViewModelMetadataContainerMetapanel, .ytReelMetapanelViewModelHost { position: static !important; padding: 0 !important; margin: 0 !important; }
    .ytReelMetapanelViewModelMetapanelItem:has(.ytReelChannelBarViewModelHost) { position: fixed !important; left: var(--side) !important; top: 12px !important; width: var(--column) !important; height: auto !important; margin: 0 !important; padding: 0 !important; }
    .ytReelChannelBarViewModelHost { display: flex !important; flex-direction: column !important; align-items: center !important; gap: 12px !important; height: auto !important; width: 100% !important; margin: 0 !important; }
    .ytReelChannelBarViewModelHost > * { margin: 0 !important; padding: 0 !important; }
    .ytReelChannelBarViewModelChannelName { font: 500 15px/20px Roboto, Arial, sans-serif !important; text-align: center !important; white-space: normal !important; overflow-wrap: anywhere !important; height: auto !important; max-width: 100% !important; }
    .ytReelChannelBarViewModelReelSubscribeButton button { border: 1.5px solid #000 !important; border-radius: 18px !important; height: 36px !important; font: 500 14px/33px Roboto, Arial, sans-serif !important; }
    .ytReelMetapanelViewModelMetapanelItem:has(yt-shorts-video-title-view-model) { position: fixed !important; left: 12px !important; bottom: 8px !important; width: calc(100vw - 24px) !important; height: 24px !important; margin: 0 !important; padding: 0 !important; }
    yt-shorts-video-title-view-model, yt-shorts-video-title-view-model * { font: 500 17px/24px Roboto, Arial, sans-serif !important; white-space: nowrap !important; overflow: hidden !important; text-overflow: ellipsis !important; margin: 0 !important; padding: 0 !important; max-width: 100% !important; }
    .ytReelPlayerOverlayViewModelActionsContainer { position: fixed !important; left: var(--side) !important; width: var(--column) !important; bottom: calc(100vh - var(--high) - 12px) !important; padding: 0 !important; margin: 0 !important; }
    .ytwReelActionBarViewModelHost { display: flex !important; flex-direction: column !important; align-items: center !important; gap: 14px !important; width: 100% !important; padding: 0 !important; margin: 0 !important; }
    .ytwReelActionBarViewModelHostMobileActionButton { margin: 0 !important; padding: 0 !important; }
    .ytSpecButtonShapeWithLabelLabel, .ytSpecButtonShapeWithLabelLabel * { font: 500 14px/18px Roboto, Arial, sans-serif !important; }
    .reel-player-overlay-top-bar { position: fixed !important; left: auto !important; right: 12px !important; top: auto !important; bottom: 34px !important; width: 32px !important; height: 32px !important; padding: 0 !important; }
    [alpine-talk] { --high: calc(44vh - 24px); }   /* comments are open: the film is smaller and whole above them */
    [alpine-talk] .ytReelPlayerOverlayViewModelActionsContainer, [alpine-talk] .reel-player-overlay-top-bar { display: none !important; }
    [alpine-night] ytm-engagement-panel.is-shorts-style { filter: invert(1) brightness(1.25) !important; }
    [alpine-night] ytm-engagement-panel.is-shorts-style img { filter: brightness(.8) invert(1) !important; }
    ytw-scrim { background: none !important; }
    ytm-engagement-panel.is-shorts-style { top: 44vh !important; height: 56vh !important; }
    ytm-engagement-panel.is-shorts-style .engagement-panel-container { height: 56vh !important; max-height: 56vh !important; border: 0 !important; border-top: 2px solid currentColor !important; border-radius: 0 !important; box-shadow: none !important; }`);

  // ---- the play head of a Short: YouTube's own is a hair at the very edge. It goes on in steps, each one a small refresh. ----
  const STEP = 2000;
  let bar = null, at = -1, dusk = '';
  const film = () => document.querySelector('#shorts-video video, #movie_player video');
  const make = () => {
    const box = document.createElement('div'), line = document.createElement('div'), done = document.createElement('div'), head = document.createElement('div');
    const put = (e, css) => { for (const [k, v] of Object.entries(css)) e.style.setProperty(k, v, 'important'); return e; };
    put(box, { position: 'fixed', left: '12px', width: 'calc(100vw - 68px)', bottom: '36px', height: '28px', 'z-index': 2147483000, cursor: 'pointer', background: '#fff' });
    put(line, { position: 'absolute', left: 0, right: 0, top: '13px', height: '2px', background: '#000' });
    put(done, { position: 'absolute', left: 0, top: '11px', height: '6px', background: '#000', width: 0 });
    put(head, { position: 'absolute', left: 0, top: '6px', width: '16px', height: '16px', 'margin-left': '-8px', 'border-radius': '8px', background: '#000' });
    box.setAttribute('role', 'slider'); box.setAttribute('aria-label', 'Play head'); box.append(line, done, head);
    for (const k of ['pointerdown', 'pointerup', 'mousedown', 'mouseup', 'touchstart', 'touchend', 'click']) box.addEventListener(k, e => {
      e.stopPropagation(); if (k !== 'pointerdown') return;
      const r = box.getBoundingClientRect(), v = film(); if (v?.duration) { v.currentTime = Math.max(0, Math.min(.999, (e.clientX - r.left) / r.width)) * v.duration; at = -1; show(); }
    });
    return Object.assign(box, { go: p => { done.style.setProperty('width', p + '%', 'important'); head.style.setProperty('left', p + '%', 'important'); } });
  };
  const show = () => {
    const v = film(); if (!bar?.isConnected || !v?.duration) return;
    const p = Math.round(v.currentTime / v.duration * 1000) / 10;
    if (p !== at) bar.go(at = p);
  };

  const set = (sheet, on) => {
    const has = document.adoptedStyleSheets.includes(sheet);
    if (on !== has) document.adoptedStyleSheets = on ? [...document.adoptedStyleSheets, sheet] : document.adoptedStyleSheets.filter(s => s !== sheet);
  };
  const keep = () => {
    const short = /^\/shorts\/./.test(location.pathname), root = document.documentElement;
    if (!root) return;
    const panel = short && document.querySelector('ytm-engagement-panel.is-shorts-style'), talk = !!panel && panel.checkVisibility({ opacityProperty: true, visibilityProperty: true });
    if (talk !== root.hasAttribute('alpine-talk')) root.toggleAttribute('alpine-talk', talk);
    const ground = talk && /\d+/.exec(getComputedStyle(panel.querySelector('.engagement-panel-container') || panel).backgroundColor), night = !!ground && +ground[0] < 90;   // YouTube's dark setting
    if (night !== root.hasAttribute('alpine-night')) root.toggleAttribute('alpine-night', night);
    // YouTube's bar over a film is black on its light pages too: found out once for each page, as our own white hides it afterwards.
    const dim = +(/\d+/.exec(getComputedStyle(root).backgroundColor)?.[0] ?? 255) < 90, here = location.href, was = root.hasAttribute('alpine-dusk');
    if (dim !== root.hasAttribute('alpine-dim')) root.toggleAttribute('alpine-dim', dim);
    if (was && (dim || short || here !== dusk)) root.removeAttribute('alpine-dusk');
    else if (!was && !dim && !short) {
      const top = document.querySelector('.mobile-topbar-header-background'), c = top && getComputedStyle(top).backgroundColor;
      if (c && !/, 0\)$/.test(c) && +/\d+/.exec(c)[0] < 90) dusk = here, root.setAttribute('alpine-dusk', '');
    }
    for (const id of ['movie_player', 'player-control-container']) document.getElementById(id)?.setAttribute('alpine-own', '');   // on a page that is turned round the player keeps its colours, as its film does
    if (bar) bar.style.setProperty('display', talk ? 'none' : 'block', 'important');
    set(player, !short); set(shorts, short);
    if (short && !bar?.isConnected) { bar ??= make(); document.documentElement.append(bar); at = -1; show(); }
    if (!short && bar?.isConnected) bar.remove();
  };
  keep(); setInterval(() => { keep(); if (bar?.isConnected) show(); }, STEP);
  addEventListener('navigate', keep); document.addEventListener('yt-navigate-finish', keep); document.addEventListener('seeked', () => { at = -1; show(); }, true);
  return { keep, thumbs: true, short: () => /^\/shorts\/./.test(location.pathname) && !document.documentElement.hasAttribute('alpine-talk'), light: () => /^\/shorts\/./.test(location.pathname) };   // light: this page has our own colours
})();
