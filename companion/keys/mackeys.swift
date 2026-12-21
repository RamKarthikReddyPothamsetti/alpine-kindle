// mackeys: sends the Mac's typing to the Kindle (apps/SPEC-mackeys.md section 1).
// All decisions live in Logic below (plain functions, no system calls); `--test` feeds made-up events through it.
// The rest is the Mac plumbing around it. Threads (the lock order is always `lock`, then `cond`):
//   tap thread    the event tap's callback: lock, decide, enqueue lines, answer swallow or pass. Never waits for anything else.
//   io thread     writes the queued lines to stdout (300 ms each at most).
//   timers        check the relay and secure input independently of writes. AX runs on its own serial queue.
//   control       reads stdin: keys.py says `line ok` / `line gone`; the end of stdin (keys.py is gone) ends us.
//   main          only draws the small sign. Signals and system notifications arrive on other threads and only call apply().
// The way back to the Mac is always "stop swallowing": every failing path ends in that, or in the end of the program,
// which removes the tap (the system then passes every key).
// The mouse (SPEC-mackeys 3): while switched the tap takes every mouse event too and the real pointer is frozen and hidden by `Pointer`.
// The pointer is given back by four independent things: (1) every edge of `switched` calls syncPointer; (2) housekeeping (12 ms)
// compares the pointer with `switched` and fixes a difference; (3) shutdown, lineFailed and atexit close the Pointer; (4) a guardian
// process (`mackeys --guard`, own session) holds the read end of a pipe whose write end only we hold: when we end in ANY way (kill -9,
// crash) the pipe closes and it gives the pointer back; it does the same when we are stopped (SIGSTOP). keys.py also runs `--release`.
import Foundation
import CoreGraphics
import Carbon
import AppKit
import ApplicationServices
import Darwin

let MASK_FN: UInt64 = 1 << 23
let MASK_CAPS: UInt64 = 1 << 16
let MASK_SHIFT: UInt64 = 1 << 17
let MASK_CONTROL: UInt64 = 1 << 18
let MASK_ALT: UInt64 = 1 << 19
let MASK_COMMAND: UInt64 = 1 << 20
let DEV_LCMD: UInt64 = 0x08  // NX_DEVICELCMDKEYMASK, NX_DEVICERCMDKEYMASK: which Command key a flag change is about
let DEV_RCMD: UInt64 = 0x10
let LEFT_COMMAND: Int = 55
let RIGHT_COMMAND: Int = 54
let CAPS_LOCK: Int = 57
let FLICK_MAX: Double = 0.7  // s from the first Command down to the last Command up
// How long the line may be slow before the Mac takes its keys back by itself. 0.3 and 0.6 s threw him out in the middle of his work
// whenever the Mac was busy (20 Dec 2026). Both Command keys always work at once, without the line; an ended keys.py is seen at once too.
let WRITE_LIMIT: Double = 2.0
let LINE_LIMIT: Double = 2.5
let TAP_STOPS = 5  // macOS switches a slow tap off: so often in 30 s we switch it on again, then we end and keys.py starts a new one
let MOUSE_GAP: Double = 0.02  // s between two `m` lines, and between two `w` lines: at most 50 a second of each

/// One mouse event as the tap sees it. kind .move: dx, dy are the deltas and button is the held button of a drag (-1 = none);
/// .down / .up: button 0 left, 1 right, 2 and up the others; .wheel: dy is already "positive = content moves up".
struct MouseInput {
    enum Kind { case move, down, up, wheel }
    let kind: Kind
    let button: Int
    let dx: Int
    let dy: Int
    let time: Double
}

struct KeyInput {
    enum Kind: String { case down, up, repeatKey = "repeat" }
    let kind: Kind
    let keycode: Int
    let flags: UInt64
    let letters: String
    let time: Double
}

struct KeyOutcome {
    var lines: [String]
    var swallow: Bool
    var notice = false  // the flick came while only the Kindle's line is missing: tell him, change nothing
    var paste = false   // Cmd+V down taken: the runtime reads the clipboard off the tap thread
}

struct Logic {
    enum FlickStage { case idle, oneDown(UInt16), bothDown, oneUp }

    var switched = false
    var stage: FlickStage = .idle
    var flickStart: Double = 0
    var cmdDown: Set<UInt16> = []
    var kindleDown: Set<Int> = []  // keys whose down went to the Kindle: their repeats and up are swallowed, also after a switch
    var lastDot: Double = 0
    var lineUsable = true
    var secure = false
    var locked = false
    var asleep = false
    var session = true
    var tapOk = true
    enum Block { case display, notification, inactive }
    var blocks: Set<Block> = []
    // The mouse (SPEC-mackeys 3.1). Movement and wheel wait here and go out at most every MOUSE_GAP; a button or key line forces them out first.
    var pendX = 0, pendY = 0, pendW = 0
    var lastM = -1e9, lastW = -1e9
    var leftSent = false              // `b 1` went out and `b 0` has not yet
    var macButtons: Set<Int> = []     // buttons whose down went to the Mac: their drags and their up stay with the Mac
    var takenButtons: Set<Int> = []   // buttons whose down we took: their up is taken too (the Mac never saw the down)

    mutating func block(_ reason: Block, _ on: Bool) -> [String] {
        if !on { blocks.remove(reason); return [] }
        blocks.insert(reason)
        return end()
    }

    /// The switch itself is allowed (the flick is seen) except that the Kindle may be unreachable.
    var canTrack: Bool { !secure && !locked && !asleep && session && tapOk && blocks.isEmpty }
    var safeToSwitch: Bool { lineUsable && canTrack }

    private static let names: [Int: String] = [
        36: "enter", 76: "enter", 48: "tab", 53: "esc", 51: "back", 117: "del",
        123: "left", 124: "right", 125: "down", 126: "up",
        115: "home", 119: "end", 116: "pgup", 121: "pgdn",
        122: "f1", 120: "f2", 99: "f3", 118: "f4", 96: "f5", 97: "f6",
        98: "f7", 100: "f8", 101: "f9", 109: "f10", 103: "f11", 111: "f12",
    ]
    private static let modifiers: Set<Int> = [54, 55, 56, 57, 58, 59, 60, 61, 62, 63]

    static func isNamed(_ keycode: Int) -> Bool { names[keycode] != nil }
    static func isModifier(_ keycode: Int) -> Bool { modifiers.contains(keycode) }

    /// Down or up for a flags-changed event. Only the Command keys are asked: the flags carry which of the two it is
    /// (device bits), and a source without those bits is asked for the key's state.
    static func modifierKind(keycode: Int, flags: UInt64, pressed: () -> Bool) -> KeyInput.Kind {
        guard keycode == LEFT_COMMAND || keycode == RIGHT_COMMAND else { return .down }
        if flags & MASK_COMMAND == 0 { return .up }
        let dev = flags & (DEV_LCMD | DEV_RCMD)
        if dev == 0 { return pressed() ? .down : .up }
        return dev & (keycode == LEFT_COMMAND ? DEV_LCMD : DEV_RCMD) != 0 ? .down : .up
    }

    private static func mods(_ flags: UInt64) -> String {
        var s = ""
        if flags & MASK_CONTROL != 0 { s += "c" }
        if flags & MASK_ALT != 0 { s += "a" }
        if flags & MASK_SHIFT != 0 { s += "s" }
        if flags & MASK_COMMAND != 0 { s += "m" }
        return s.isEmpty ? "-" : s
    }

    private static func cleanText(_ text: String) -> String {
        var out = String.UnicodeScalarView()
        for u in text.unicodeScalars {
            if u.value >= 0x20 && u.value != 0x7F && !(u.value >= 0x80 && u.value <= 0x9F) {
                out.append(u)
            }
        }
        return String(out)
    }

    private static func letterName(_ text: String) -> String? {
        let scalars = text.unicodeScalars.filter { $0.value >= 0x20 && $0.value != 0x7F }
        guard scalars.count == 1, let u = scalars.first else { return nil }
        // Only plain ASCII letters can be a NAME on the Kindle.
        if u.value >= 65 && u.value <= 90 { return String(UnicodeScalar(u.value + 32)!) }
        if u.value >= 97 && u.value <= 122 { return String(u) }
        return nil
    }

    static let KEY_V = 9
    static let pasteLetters = 10_000   // the most that one paste sends
    static let pasteBytes = 60         // one `t` line holds at most 63 bytes of text (apps/realkeys.h)

    /// Cmd+V (with Shift too), and no Control or Option.
    static func isPaste(_ k: KeyInput) -> Bool {
        k.keycode == KEY_V && k.flags & MASK_COMMAND != 0 && k.flags & (MASK_CONTROL | MASK_ALT) == 0
    }

    /// Where the text of a paste comes from. The tests (`--test` and MACKEYS_FAKE_CLIPBOARD, a file) never touch the real clipboard.
    static var clipboard: () -> String? = {
        if CommandLine.arguments.contains("--test") {
            guard let f = ProcessInfo.processInfo.environment["MACKEYS_FAKE_CLIPBOARD"] else { return nil }
            let fd = open(f, O_RDONLY)
            if fd < 0 { return nil }
            defer { close(fd) }
            var data = Data()
            var buf = [UInt8](repeating: 0, count: 4096)
            while true {
                let n = buf.withUnsafeMutableBytes { read(fd, $0.baseAddress, $0.count) }
                if n > 0 { data.append(contentsOf: buf[0..<n]) }
                else if n == 0 { break }
                else if errno != EINTR { break }
            }
            return String(data: data, encoding: .utf8)
        }
        return NSPasteboard.general.string(forType: .string)
    }

    /// A paste as the Kindle takes it (SPEC-mackeys 3.1): `k v m` before and `k v cm` after (the Terminal wraps them for bracketed paste),
    /// pieces of text in `t` lines of at most 60 bytes (never cut inside a letter), each line break `k enter -` (\r\n is one), a tab one space,
    /// other control characters left out, at most 10,000 letters. Empty: nothing at all.
    static func pasteLines(_ text: String) -> [String] {
        var lines = ["k v m"], piece = String.UnicodeScalarView(), bytes = 0, letters = 0, any = false, afterCR = false
        func flush() {
            if !piece.isEmpty { lines.append("t " + String(piece)); piece = String.UnicodeScalarView(); bytes = 0 }
        }
        for u in text.unicodeScalars {
            if letters >= pasteLetters { break }
            let v = u.value
            if v == 10 || v == 13 {
                if v == 10 && afterCR { afterCR = false; continue }
                afterCR = v == 13
                flush(); lines.append("k enter -"); letters += 1; any = true
                continue
            }
            afterCR = false
            let c: Unicode.Scalar = v == 9 ? " " : u
            if c.value < 0x20 || c.value == 0x7F || (c.value >= 0x80 && c.value <= 0x9F) { continue }
            let n = String(c).utf8.count
            if bytes + n > pasteBytes { flush() }
            piece.append(c); bytes += n; letters += 1; any = true
        }
        flush()
        return any ? lines + ["k v cm"] : []
    }

    func lineFor(_ k: KeyInput) -> String? {
        if Logic.modifiers.contains(k.keycode) { return nil }
        let hasCommandish = k.flags & (MASK_CONTROL | MASK_ALT | MASK_COMMAND) != 0
        if let name = Logic.names[k.keycode] {
            return "k \(name) \(Logic.mods(k.flags))"
        }
        if hasCommandish {
            guard let letter = Logic.letterName(k.letters) else { return nil }
            return "k \(letter) \(Logic.mods(k.flags))"
        }
        let text = Logic.cleanText(k.letters)
        return text.isEmpty ? nil : "t \(text)"
    }

    mutating func clearFlick() {
        stage = .idle
        cmdDown.removeAll()
    }

    private mutating func mouseDue(_ t: Double, _ lines: inout [String]) {
        if (pendX != 0 || pendY != 0) && t - lastM >= MOUSE_GAP { lines.append("m \(pendX) \(pendY)"); pendX = 0; pendY = 0; lastM = t }
        if pendW != 0 && t - lastW >= MOUSE_GAP { lines.append("w \(pendW)"); pendW = 0; lastW = t }
    }

    /// Order beats the rate: before a button or key line (and before `off`) what waits goes out now.
    private mutating func mouseFlush(_ lines: inout [String], _ t: Double?) {
        if pendX != 0 || pendY != 0 { lines.append("m \(pendX) \(pendY)"); pendX = 0; pendY = 0; if let t { lastM = t } }
        if pendW != 0 { lines.append("w \(pendW)"); pendW = 0; if let t { lastW = t } }
    }

    private mutating func mouseDrop() { pendX = 0; pendY = 0; pendW = 0; leftSent = false }

    /// The end of a stay on the Kindle: what waits, then the button up (every `b 1` gets its `b 0`), then the caller's `off`.
    private mutating func mouseFinish(_ lines: inout [String]) {
        mouseFlush(&lines, nil)
        if leftSent { lines.append("b 0"); leftSent = false }
    }

    private mutating func back(lines: inout [String], allowOff: Bool) {
        guard switched else { return }
        switched = false
        lastDot = 0
        clearFlick()
        if allowOff && lineUsable { mouseFinish(&lines); lines.append("off") } else { mouseDrop() }  // no line: nothing can be sent
    }

    mutating func key(_ k: KeyInput, deferPaste: Bool = false) -> KeyOutcome {
        var lines: [String] = []
        var notice = false
        var wantsPaste = false
        if switched && !safeToSwitch { back(lines: &lines, allowOff: lineUsable) }
        var swallow = switched   // where this event goes: to the Kindle (true) or to the Mac
        var toKindle = switched  // whether it may make a line
        let kc = k.keycode
        let isCmd = kc == LEFT_COMMAND || kc == RIGHT_COMMAND

        // A key's repeats and its up go where its down went, so that neither side is left with a key it thinks is held.
        if kc == CAPS_LOCK {
            swallow = false  // the LED and the Mac's flags follow the key anyway
        } else if !Logic.modifiers.contains(kc) {
            switch k.kind {
            case .down:
                if switched { kindleDown.insert(kc) } else { kindleDown.remove(kc) }
            case .repeatKey:
                // The tap may have started after the down. Only forward known tablet repeats.
                swallow = kindleDown.contains(kc)
                toKindle = switched && swallow
            case .up:
                swallow = kindleDown.remove(kc) != nil
                toKindle = false
            }
        }

        let extraMods = k.flags & (MASK_SHIFT | MASK_CONTROL | MASK_ALT | MASK_FN) != 0
        if !isCmd || k.kind == .repeatKey {
            stage = .idle
        } else if k.kind == .down {
            let c = UInt16(kc)
            if cmdDown.contains(c) {
                stage = .idle
            } else {
                let before = cmdDown.count
                cmdDown.insert(c)
                if extraMods || !canTrack {
                    stage = .idle
                } else if before == 0 {
                    if case .idle = stage { stage = .oneDown(c); flickStart = k.time } else { stage = .idle }
                } else if before == 1, case .oneDown(let first) = stage, first != c {
                    stage = .bothDown
                } else {
                    stage = .idle
                }
            }
        } else {
            let c = UInt16(kc)
            let had = cmdDown.remove(c) != nil
            if !had || extraMods {
                stage = .idle
            } else {
                switch stage {
                case .bothDown:
                    stage = cmdDown.count == 1 ? .oneUp : .idle
                case .oneUp:
                    stage = .idle
                    if cmdDown.isEmpty && k.time - flickStart <= FLICK_MAX {
                        if switched {
                            switched = false
                            lastDot = 0
                            mouseFinish(&lines)
                            lines.append("off")
                        } else if safeToSwitch {
                            switched = true
                            lastDot = k.time
                            mouseDrop()
                            lastM = -1e9; lastW = -1e9
                            lines.append("on")
                        } else if canTrack {
                            notice = true
                        }
                    }
                default:
                    stage = .idle
                }
            }
        }
        // No Command flag on any event means no Command key is down, whatever we missed.
        if k.flags & MASK_COMMAND == 0 { cmdDown.removeAll() }

        if toKindle && (k.kind == .down || k.kind == .repeatKey) {
            if Logic.isPaste(k) {
                // Cmd+V: the Mac's clipboard as text lines, once per press (a held key does not paste again). Never logged.
                if k.kind == .down {
                    if deferPaste {
                        mouseFlush(&lines, k.time)
                        wantsPaste = true
                    } else if let text = Logic.clipboard() {
                        let paste = Logic.pasteLines(text)
                        if !paste.isEmpty { mouseFlush(&lines, k.time); lines += paste }
                    }
                }
            } else if let line = lineFor(k) {
                mouseFlush(&lines, k.time)
                lines.append(line)
            }
        }
        return KeyOutcome(lines: lines, swallow: swallow, notice: notice, paste: wantsPaste)
    }

    /// A mouse event (SPEC-mackeys 3.1, 3.2). While switched every one is taken, except the drag and the up of a button whose down
    /// the Mac has already seen. Not switched: everything passes; only the ownership of buttons is remembered.
    mutating func mouse(_ m: MouseInput) -> KeyOutcome {
        var lines: [String] = []
        if switched && !safeToSwitch { back(lines: &lines, allowOff: lineUsable) }
        var swallow = false
        let b = m.button
        switch m.kind {
        case .down:
            stage = .idle  // a click is no flick
            if switched {
                swallow = true
                macButtons.remove(b); takenButtons.insert(b)
                if b == 0 && !leftSent { mouseFlush(&lines, m.time); lines.append("b 1"); leftSent = true }
                if b == 1 && !leftSent { mouseFlush(&lines, m.time); lines.append("k esc -") }  // the right button (two fingers) is Back
            } else {
                macButtons.insert(b); takenButtons.remove(b)
            }
        case .up:
            if macButtons.remove(b) == nil, takenButtons.remove(b) != nil {
                swallow = true
                if b == 0 && leftSent { mouseFlush(&lines, m.time); lines.append("b 0"); leftSent = false }
            }
        case .move:
            if switched && !(b >= 0 && macButtons.contains(b)) {
                swallow = true
                pendX += m.dx; pendY += m.dy
                mouseDue(m.time, &lines)
            }
        case .wheel:
            if switched {
                swallow = true
                pendW += m.dy
                mouseDue(m.time, &lines)
            }
        }
        return KeyOutcome(lines: lines, swallow: swallow)
    }

    mutating func setLine(usable: Bool) -> [String] {
        lineUsable = usable
        var lines: [String] = []
        if !usable {
            clearFlick()
            back(lines: &lines, allowOff: false)
        }
        return lines
    }

    mutating func writeResult(ms: Double) -> [String] {
        if ms < 0 || ms > WRITE_LIMIT * 1000 { return setLine(usable: false) }
        return []
    }

    private mutating func safety(_ isSafe: Bool, lines: inout [String]) {
        if !isSafe {
            clearFlick()
            back(lines: &lines, allowOff: true)
        }
    }

    mutating func setSecure(_ on: Bool) -> [String] {
        secure = on
        var lines: [String] = []
        if on { safety(false, lines: &lines) }
        return lines
    }

    mutating func setLocked(_ on: Bool) -> [String] {
        locked = on
        var lines: [String] = []
        if on { safety(false, lines: &lines) }
        return lines
    }

    mutating func setAsleep(_ on: Bool) -> [String] {
        asleep = on
        var lines: [String] = []
        if on { safety(false, lines: &lines) }
        return lines
    }

    mutating func setSession(_ active: Bool) -> [String] {
        session = active
        var lines: [String] = []
        if !active { safety(false, lines: &lines) }
        return lines
    }

    mutating func setTap(_ ok: Bool) -> [String] {
        tapOk = ok
        var lines: [String] = []
        if !ok {
            kindleDown.removeAll()
            macButtons.removeAll(); takenButtons.removeAll()
            safety(false, lines: &lines)
        }
        return lines
    }

    mutating func tick(_ now: Double) -> [String] {
        guard switched && lineUsable else { return [] }
        var lines: [String] = []
        mouseDue(now, &lines)
        if now - lastDot >= 2.0 { lastDot = now; lines.append(".") }
        return lines
    }

    /// After a tap that macOS stopped for a moment: on again as it was, with nothing held.
    mutating func resume(_ t: Double) -> [String] {
        guard safeToSwitch && !switched else { return [] }
        switched = true
        lastDot = t
        mouseDrop()
        lastM = -1e9; lastW = -1e9
        return ["on"]
    }

    mutating func end() -> [String] {
        clearFlick()
        var lines: [String] = []
        back(lines: &lines, allowOff: true)
        return lines
    }
}

func parseBool(_ s: String) -> Bool? {
    switch s {
    case "1", "on", "ok": return true
    case "0", "off", "disabled", "gone": return false
    default: return nil
    }
}

func parseNumber(_ s: String) -> UInt64? {
    if s.hasPrefix("0x") || s.hasPrefix("0X") { return UInt64(s.dropFirst(2), radix: 16) }
    return UInt64(s)
}

func complain(_ text: String) {
    FileHandle.standardError.write((text + "\n").data(using: .utf8)!)
}

// MARK: - Keyboard layout (cached: the tap's callback must never wait for the system)

final class Layouts: @unchecked Sendable {
    struct One { let data: Data; let kbd: UInt32 }
    private let lock = NSLock()
    private var current: One?
    private var ascii: One?

    /// Reads the layouts (copying their bytes). Main thread only: the text input services are not made for other threads.
    func refresh() {
        let kbd = UInt32(LMGetKbdType())
        func load(_ src: TISInputSource?) -> One? {
            guard let src = src, let raw = TISGetInputSourceProperty(src, kTISPropertyUnicodeKeyLayoutData) else { return nil }
            defer { withExtendedLifetime(src) {} }
            let cf = Unmanaged<CFData>.fromOpaque(raw).takeUnretainedValue()
            return One(data: Data(bytes: CFDataGetBytePtr(cf), count: CFDataGetLength(cf)), kbd: kbd)
        }
        let c = load(TISCopyCurrentKeyboardLayoutInputSource()?.takeRetainedValue())
        let a = load(TISCopyCurrentASCIICapableKeyboardLayoutInputSource()?.takeRetainedValue())
        lock.lock(); current = c ?? a; ascii = a; lock.unlock()
    }

    /// What the key gives with Shift / Caps Lock only (no dead keys). asciiLayout: from the layout that can type
    /// Latin letters (for Ctrl, Alt and Cmd chords: Ctrl+C is Ctrl+C on a Russian layout too).
    func letters(keycode: Int, flags: UInt64, asciiLayout: Bool) -> String {
        lock.lock()
        let l = asciiLayout ? (ascii ?? current) : current
        lock.unlock()
        guard (0...127).contains(keycode), let layout = l else { return "" }
        return layout.data.withUnsafeBytes { buf -> String in
            guard let base = buf.baseAddress else { return "" }
            var state: UInt32 = 0
            if flags & MASK_SHIFT != 0 { state |= UInt32(shiftKey >> 8) }
            if flags & MASK_CAPS != 0 { state |= UInt32(alphaLock >> 8) }
            var dead: UInt32 = 0
            var chars = [UniChar](repeating: 0, count: 8)
            var length = 0
            let status = UCKeyTranslate(base.assumingMemoryBound(to: UCKeyboardLayout.self), UInt16(truncatingIfNeeded: keycode),
                                        UInt16(kUCKeyActionDown), state, layout.kbd, OptionBits(kUCKeyTranslateNoDeadKeysMask),
                                        &dead, chars.count, &length, &chars)
            return status == noErr && length > 0 && length <= chars.count ? String(utf16CodeUnits: chars, count: length) : ""
        }
    }
}

// mackeys --test: one event per line; prints the lines it would send and, for each event, "swallow" or "pass"
// (and "notice" before that when the sign "No app on the Kindle takes keys" would show). Event lines:
//   down|up|repeat KEYCODE FLAGS TIME LETTERS
//   flags KEYCODE FLAGS TIME      (a modifier key changed: the kind is worked out from FLAGS, as the tap does)
//   write MS TIME | line ok|gone TIME | tick TIME | end TIME
//   secure|lock|sleep|session 0|1 TIME | tap ok|disabled TIME
//   mdown|mup BUTTON TIME | mmove DX DY TIME [DRAGBUTTON] | wheel DY TIME     (the mouse; same answers)
//   layout KEYCODE FLAGS TIME     (prints "letters TEXT": what the current keyboard layout gives, via the cache)
func emit(_ lines: [String], _ decision: String, notice: Bool = false) {
    for line in lines { print(line) }
    if notice { print("notice") }
    print(decision)
}

func runTest() -> Int32 {
    var logic = Logic()
    let layouts = Layouts()
    layouts.refresh()
    while let raw = readLine() {
        if raw.isEmpty { continue }
        let p = raw.split(separator: " ", maxSplits: 4, omittingEmptySubsequences: false).map(String.init)
        let kind = p[0]
        switch kind {
        case "down", "up", "repeat", "flags":
            guard p.count >= 4, let kc = Int(p[1]), let flags = parseNumber(p[2]), let time = Double(p[3]) else {
                complain("bad event: \(raw)"); return 2
            }
            let letters = p.count > 4 ? p[4] : ""
            let kk: KeyInput.Kind
            switch kind {
            case "down": kk = .down
            case "up": kk = .up
            case "repeat": kk = .repeatKey
            default: kk = Logic.modifierKind(keycode: kc, flags: flags, pressed: { letters == "1" })
            }
            let out = logic.key(KeyInput(kind: kk, keycode: kc, flags: flags, letters: kind == "flags" ? "" : letters, time: time))
            emit(out.lines, out.swallow ? "swallow" : "pass", notice: out.notice)
        case "mdown", "mup", "mmove", "wheel":
            let m: MouseInput
            switch kind {
            case "mdown", "mup":
                guard p.count >= 3, let b = Int(p[1]), let t = Double(p[2]) else { complain("bad event: \(raw)"); return 2 }
                m = MouseInput(kind: kind == "mdown" ? .down : .up, button: b, dx: 0, dy: 0, time: t)
            case "mmove":
                guard p.count >= 4, let dx = Int(p[1]), let dy = Int(p[2]), let t = Double(p[3]) else { complain("bad event: \(raw)"); return 2 }
                m = MouseInput(kind: .move, button: p.count > 4 ? Int(p[4]) ?? -1 : -1, dx: dx, dy: dy, time: t)
            default:
                guard p.count >= 3, let dy = Int(p[1]), let t = Double(p[2]) else { complain("bad event: \(raw)"); return 2 }
                m = MouseInput(kind: .wheel, button: -1, dx: 0, dy: dy, time: t)
            }
            let out = logic.mouse(m)
            emit(out.lines, out.swallow ? "swallow" : "pass")
        case "layout":
            guard p.count >= 4, let kc = Int(p[1]), let flags = parseNumber(p[2]) else { return 2 }
            emit(["letters " + layouts.letters(keycode: kc, flags: flags, asciiLayout: false)], "pass")
        case "write":
            guard p.count >= 3, let ms = Double(p[1]), let _ = Double(p[2]) else { return 2 }
            emit(logic.writeResult(ms: ms), "pass")
        case "line":
            guard p.count >= 3, let v = parseBool(p[1]), let _ = Double(p[2]) else { return 2 }
            emit(logic.setLine(usable: v), "pass")
        case "tick":
            guard p.count >= 2, let time = Double(p[1]) else { return 2 }
            emit(logic.tick(time), "pass")
        case "end":
            guard p.count >= 2, let _ = Double(p[1]) else { return 2 }
            emit(logic.end(), "pass")
        case "secure", "lock", "sleep", "session", "tap":
            let arg = p.count > 1 ? p[1] : ""
            guard p.count >= 3, let v = parseBool(arg), let _ = Double(p[2]) else { return 2 }
            let lines: [String]
            switch kind {
            case "secure": lines = logic.setSecure(v)
            case "lock": lines = logic.setLocked(v)
            case "sleep": lines = logic.setAsleep(v)
            case "session": lines = logic.setSession(v)
            default: lines = logic.setTap(v)
            }
            emit(lines, "pass")
        default:
            complain("bad event: \(raw)"); return 2
        }
        fflush(stdout)
    }
    return 0
}

func currentSession() -> (active: Bool, locked: Bool) {
    guard let d = CGSessionCopyCurrentDictionary() as? [String: Any] else { return (false, true) }
    func flag(_ key: String) -> Bool {
        if let n = d[key] as? NSNumber { return n.boolValue }
        if let b = d[key] as? Bool { return b }
        return false
    }
    return (flag("kCGSSessionOnConsoleKey"), flag("CGSSessionScreenIsLocked"))
}

// MARK: - The sign (main thread only)

@MainActor final class Sign {
    let panel: NSPanel
    let label: NSTextField
    var typing = false
    var noticeOn = false
    var noticeGen = 0

    init() {
        let w: CGFloat = 250, h: CGFloat = 34
        panel = NSPanel(contentRect: NSRect(x: 0, y: 0, width: w, height: h),
                        styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
        panel.level = .floating
        panel.isOpaque = false
        panel.backgroundColor = .clear
        panel.hasShadow = true
        panel.ignoresMouseEvents = true
        panel.hidesOnDeactivate = false
        panel.becomesKeyOnlyIfNeeded = true
        panel.isReleasedWhenClosed = false
        panel.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary]
        let effect = NSVisualEffectView(frame: NSRect(x: 0, y: 0, width: w, height: h))
        effect.material = .hudWindow
        effect.blendingMode = .behindWindow
        effect.state = .active
        effect.wantsLayer = true
        effect.layer?.cornerRadius = 9
        effect.layer?.masksToBounds = true
        label = NSTextField(labelWithString: "")
        label.font = NSFont.systemFont(ofSize: 13, weight: .medium)
        label.textColor = .white
        label.alignment = .center
        label.frame = NSRect(x: 8, y: (h - 17) / 2, width: w - 16, height: 17)
        effect.addSubview(label)
        panel.contentView = effect
    }

    func setTyping(_ on: Bool) { typing = on; refresh() }

    func notice(seconds: Double) {
        noticeOn = true
        noticeGen += 1
        let gen = noticeGen
        refresh()
        DispatchQueue.main.asyncAfter(deadline: .now() + seconds) { [self] in
            MainActor.assumeIsolated { if gen == noticeGen { noticeOn = false; refresh() } }
        }
    }

    private func refresh() {
        guard typing || noticeOn else { panel.orderOut(nil); return }
        label.stringValue = typing ? "Typing on the Kindle" : "No app on the Kindle takes keys"
        if let screen = NSScreen.main ?? NSScreen.screens.first {
            let f = screen.visibleFrame
            panel.setFrameOrigin(NSPoint(x: f.maxX - panel.frame.width - 12, y: f.maxY - panel.frame.height - 12))
        }
        panel.orderFrontRegardless()
    }
}

// Never ask AX for the contents of a field.
func takeLock(_ path: String) {
    let fd = open(path, O_CREAT | O_RDWR | O_CLOEXEC | O_NOFOLLOW, 0o600)
    guard fd >= 0 && flock(fd, LOCK_EX | LOCK_NB) == 0 else {
        complain("mackeys: cannot lock the keyboard (already running?)")
        exit(3)
    }
    // Leave the descriptor open until exit, including while the tap is being torn down.
}

// MARK: - The real pointer

/// Freezes and hides the Mac's pointer while switched (SPEC-mackeys 3.2) and gives it back. `.log` and `.off` never touch the system:
/// the tests use them (MACKEYS_POINTER_LOG=FILE: one word per action is appended to FILE).
final class Pointer: @unchecked Sendable {
    enum Mode { case real, log(String), off }
    let mode: Mode
    private let lock = NSLock()
    private var grabbed = false
    private var closed = false
    private var hidden = false

    init(_ mode: Mode) { self.mode = mode }

    static func fromEnvironment(real: Bool) -> Pointer {
        if let path = ProcessInfo.processInfo.environment["MACKEYS_POINTER_LOG"], !path.isEmpty { return Pointer(.log(path)) }
        return Pointer(real ? .real : .off)
    }

    var isGrabbed: Bool { lock.lock(); defer { lock.unlock() }; return grabbed }

    func set(_ want: Bool) {
        lock.lock(); defer { lock.unlock() }
        if want == grabbed { return }
        if want && closed { return }
        grabbed = want
        act(want ? "grab" : "release")
    }

    /// For good: nothing grabs again (the program is ending).
    func close() {
        lock.lock(); defer { lock.unlock() }
        closed = true
        if grabbed { grabbed = false; act("release") }
    }

    /// Unconditional: associate the mouse and the pointer again (start-up, and `--release`).
    func reset() {
        lock.lock(); defer { lock.unlock() }
        grabbed = false
        act("reset")
    }

    private func act(_ what: String) {
        switch mode {
        case .off: break
        case .log(let path): Pointer.append(path, what)
        case .real:
            if what == "grab" {
                CGAssociateMouseAndMouseCursorPosition(0)
                hideCursor()
            } else {
                if hidden { CGDisplayShowCursor(CGMainDisplayID()); hidden = false }
                CGAssociateMouseAndMouseCursorPosition(1)
            }
        }
    }

    static func append(_ path: String, _ word: String) {
        guard let f = fopen(path, "a") else { return }
        fputs(word + "\n", f)
        fclose(f)
    }

    /// A program in the background may hide the pointer only with the connection property that Apple's own tools use.
    /// Not there or not working: the pointer is frozen but stays visible (it comes back the same way).
    private func hideCursor() {
        typealias DefaultConnection = @convention(c) () -> Int32
        typealias SetProperty = @convention(c) (Int32, Int32, CFString, CFTypeRef) -> Int32
        let here = UnsafeMutableRawPointer(bitPattern: -2)  // RTLD_DEFAULT
        if let c = dlsym(here, "_CGSDefaultConnection"), let p = dlsym(here, "CGSSetConnectionProperty"), let yes = kCFBooleanTrue {
            let cid = unsafeBitCast(c, to: DefaultConnection.self)()
            _ = unsafeBitCast(p, to: SetProperty.self)(cid, cid, "SetsCursorInBackground" as CFString, yes)
        }
        CGDisplayHideCursor(CGMainDisplayID())
        hidden = true
    }
}

nonisolated(unsafe) var globalPointer: Pointer?

func processStopped(_ pid: pid_t) -> Bool {
    var mib: [Int32] = [CTL_KERN, KERN_PROC, KERN_PROC_PID, pid]
    var info = kinfo_proc()
    var size = MemoryLayout<kinfo_proc>.stride
    guard sysctl(&mib, 4, &info, &size, nil, 0) == 0, size > 0 else { return false }
    return info.kp_proc.p_stat == 4  // SSTOP
}

/// `mackeys --guard`: started by the real program (own session, stdin = a pipe only the parent holds, stdout and stderr nowhere).
/// When the pipe closes (the parent ended in any way, kill -9 and crashes too), when the parent is gone, or while it is stopped:
/// give the pointer back. Does nothing else.
func runGuard() -> Never {
    let pointer = Pointer.fromEnvironment(real: true)
    let parent = getppid()
    var stopped = false
    while true {
        var p = pollfd(fd: STDIN_FILENO, events: Int16(POLLIN), revents: 0)
        let r = poll(&p, 1, 250)
        if r > 0 {
            var buf = [UInt8](repeating: 0, count: 64)
            let n = read(STDIN_FILENO, &buf, buf.count)
            if n == 0 || (n < 0 && errno != EINTR && errno != EAGAIN) { break }
        }
        if getppid() != parent { break }
        let st = processStopped(parent)
        if st && !stopped { pointer.reset(); if case .log(let path) = pointer.mode { Pointer.append(path, "guard: stopped") } }
        stopped = st
    }
    pointer.reset()
    if case .log(let path) = pointer.mode { Pointer.append(path, "guard: closed") }
    exit(0)
}

/// Starts the guardian; the write end of its pipe stays open in this process until it ends (close-on-exec, so no child keeps it).
func startGuardian() {
    var fds: [Int32] = [0, 0]
    guard pipe(&fds) == 0 else { return }
    _ = fcntl(fds[1], F_SETFD, FD_CLOEXEC)
    var actions: posix_spawn_file_actions_t? = nil
    var attr: posix_spawnattr_t? = nil
    posix_spawn_file_actions_init(&actions)
    posix_spawnattr_init(&attr)
    posix_spawn_file_actions_adddup2(&actions, fds[0], STDIN_FILENO)
    posix_spawn_file_actions_addopen(&actions, STDOUT_FILENO, "/dev/null", O_WRONLY, 0)
    posix_spawn_file_actions_addopen(&actions, STDERR_FILENO, "/dev/null", O_WRONLY, 0)
    posix_spawnattr_setflags(&attr, Int16(POSIX_SPAWN_SETSID | POSIX_SPAWN_CLOEXEC_DEFAULT))
    let exe = Bundle.main.executablePath ?? CommandLine.arguments[0]
    var pid: pid_t = 0
    let args: [UnsafeMutablePointer<CChar>?] = [strdup(exe), strdup("--guard"), nil]
    let rc = posix_spawn(&pid, exe, &actions, &attr, args, environ)
    for a in args { free(a) }
    posix_spawn_file_actions_destroy(&actions)
    posix_spawnattr_destroy(&attr)
    close(fds[0])
    if rc != 0 { close(fds[1]); complain("mackeys: the pointer guardian did not start (\(rc)); other ways back still work") }
}

// MARK: - Runtime

func uptimeNow() -> Double {
    var ts = timespec()
    clock_gettime(CLOCK_UPTIME_RAW, &ts)
    return Double(ts.tv_sec) + Double(ts.tv_nsec) / 1e9
}

func monoNow() -> Double {
    var ts = timespec()
    clock_gettime(CLOCK_MONOTONIC, &ts)
    return Double(ts.tv_sec) + Double(ts.tv_nsec) / 1e9
}

final class Runtime: @unchecked Sendable {
    let lock = NSLock()
    var logic = Logic()
    let sign: Sign?          // nil in `--test --live`
    let probes: Bool         // look at secure input and the session (not in `--test --live`: the test must not depend on the Mac's state)
    let layouts = Layouts()
    let cond = NSCondition()
    var queue: [(String, Int)] = []
    var generation = 0
    var lineUntil = 0.0
    var tapStops: [Double] = []
    var lastSkew = 0.0
    var testWallOffset = 0.0   // `--test --live` only: simulates a wall-clock jump
    let testTapDelay: UInt32   // `--test --live` only: widens the tapStopped window for a concurrency test
    var timers: [DispatchSourceTimer] = []
    var writing = false
    var writerStopped = false
    var tapPort: CFMachPort?
    var tapFailed = false
    var observers: [NSObjectProtocol] = []
    var signalSources: [DispatchSourceSignal] = []
    var shuttingDown = false
    var tapStopping = false
    let pointer: Pointer
    let pointerQueue = DispatchQueue(label: "mackeys-pointer")  // serial: grab and release come in the order of the edges
    let pasteQueue = DispatchQueue(label: "mackeys-paste")      // serial: clipboard reads stay off the tap thread

    init(sign: Sign?, probes: Bool, pointer: Pointer) {
        self.sign = sign
        self.probes = probes
        self.pointer = pointer
        self.testTapDelay = !probes ? (ProcessInfo.processInfo.environment["MACKEYS_TEST_TAP_DELAY_US"].flatMap { UInt32($0) } ?? 0) : 0
        // Nothing can be sent before keys.py says `line ok`.
        logic.lineUsable = false
        lastSkew = monoNow() - uptimeNow()
    }

    func now() -> Double { uptimeNow() }

    func showTyping() -> Bool {
        lock.lock()
        defer { lock.unlock() }
        return logic.switched && !shuttingDown
    }

    /// The pointer follows `switched` (read again when the job runs, so the last edge always wins).
    func syncPointer() {
        pointerQueue.async { [self] in
            lock.lock()
            let want = logic.switched && !shuttingDown
            lock.unlock()
            pointer.set(want)
        }
    }

    func syncSign() {
        syncPointer()
        guard let s = sign else { return }
        DispatchQueue.main.async { [self] in
            s.setTyping(showTyping())
        }
    }

    func signNotice() {
        guard let s = sign else { return }
        DispatchQueue.main.async { MainActor.assumeIsolated { s.notice(seconds: 1.5) } }
    }

    func enqueue(_ lines: [String]) {
        guard !lines.isEmpty else { return }
        cond.lock()
        if !writerStopped {
            for l in lines { queue.append((l, generation)) }
            cond.broadcast()
        }
        cond.unlock()
    }

    // Applies a change under the lock and sends the resulting lines / the sign.
    func apply(_ body: (inout Logic) -> [String]) {
        lock.lock()
        let was = logic.switched
        let lines = body(&logic)
        if was && !logic.switched { generation += 1 }
        let isOn = logic.switched
        enqueue(lines)
        lock.unlock()
        if was != isOn { syncSign() }
    }

    // Also check at the event boundary, in case the process itself was suspended (sleep moves CLOCK_MONOTONIC, not CLOCK_UPTIME_RAW).
    func expire(_ t: Double) -> [String] {
        let skew = monoNow() - t
        var lines: [String] = []
        if abs(skew - lastSkew) > LINE_LIMIT || t >= lineUntil {
            if logic.lineUsable { lines += logic.setLine(usable: false) }
        }
        lastSkew = skew
        return lines
    }

    func onKey(_ k: KeyInput) -> Bool {
        let secureNow = probes && IsSecureEventInputEnabled()
        lock.lock()
        if shuttingDown { lock.unlock(); return false }
        let was = logic.switched
        var lines = expire(now())
        if secureNow { lines += logic.setSecure(true) }
        if was && !logic.switched { generation += 1 }
        let out = logic.key(k, deferPaste: true)
        let isOn = logic.switched
        let stamp = generation
        enqueue(lines + out.lines)
        lock.unlock()
        if out.paste {
            pasteQueue.async { [self] in
                guard let text = Logic.clipboard() else { return }
                let paste = Logic.pasteLines(text)
                guard !paste.isEmpty else { return }
                lock.lock()
                let ok = stamp == generation && logic.safeToSwitch
                if ok { enqueue(paste) }
                lock.unlock()
            }
        }
        if was != isOn { syncSign() }
        if out.notice { signNotice() }
        return out.swallow
    }

    /// The mouse. Not switched: only buttons are looked at (who owns a drag), movement and wheel pass at once.
    func onMouse(_ m: MouseInput) -> Bool {
        lock.lock()
        if shuttingDown { lock.unlock(); return false }
        let was = logic.switched
        if !was && (m.kind == .move || m.kind == .wheel) { lock.unlock(); return false }
        let lines = was ? expire(now()) : []
        if was && !logic.switched { generation += 1 }
        let out = logic.mouse(m)
        if was && !logic.switched { generation += 1 }
        let isOn = logic.switched
        enqueue(lines + out.lines)
        lock.unlock()
        if was != isOn { syncSign() }
        return out.swallow
    }

    func control(_ raw: String) {
        switch raw {
        case "line ok", "alive":
            lock.lock()
            let was = logic.switched
            let t = now()
            enqueue(expire(t))
            // A fresh reply after sleep permits a new flick, never a resumption of typing.
            lineUntil = t + LINE_LIMIT
            _ = logic.setLine(usable: true)
            if was && !logic.switched { generation += 1; syncSign() }
            lock.unlock()
        case "line gone": apply { $0.setLine(usable: false) }
        default: break
        }
    }

    /// macOS switched the tap off (our answer came too late on a busy Mac, or the permission is gone). What was held is let go; the tap
    /// goes on again and he stays where he was. A tap that will not go on: the permission is gone, we end (3). Too often: we end (4).
    func tapStopped() {
        lock.lock()
        if shuttingDown || tapStopping { lock.unlock(); return }
        tapStopping = true
        let t = now(), port = tapPort, was = logic.switched
        tapStops = tapStops.filter { t - $0 < 30 } + [t]
        let often = tapStops.count > TAP_STOPS
        enqueue(logic.setTap(false))
        if was { generation += 1 }
        lock.unlock()
        if testTapDelay > 0 { usleep(testTapDelay) }
        if often {
            lock.lock(); tapStopping = false; lock.unlock()
            shutdown(4); return
        }
        if let port {
            if CFMachPortIsValid(port) { CGEvent.tapEnable(tap: port, enable: true) }
            if !CFMachPortIsValid(port) || !CGEvent.tapIsEnabled(tap: port) {
                lock.lock(); tapStopping = false; lock.unlock()
                shutdown(3); return
            }
        }
        lock.lock()
        enqueue(logic.setTap(true))
        if was { enqueue(logic.resume(now())) }
        if was && logic.switched { generation += 1 }
        tapStopping = false
        lock.unlock()
        syncSign()
        complain("mackeys: macOS stopped the keys and mouse for a moment; they are on again")
    }

    // The tap is gone for good, or we are told to go. Stop the relay too.
    func shutdown(_ status: Int32 = 0) {
        lock.lock()
        if shuttingDown { lock.unlock(); return }
        shuttingDown = true
        let port = tapPort
        enqueue(logic.setTap(false))
        lock.unlock()
        if let port { CGEvent.tapEnable(tap: port, enable: false) }
        pointer.close()  // the pointer first, before anything can wait
        syncSign()
        // Give the off line its 300 ms and a little more, then go.
        let deadline = now() + 0.7
        cond.lock()
        while (!queue.isEmpty || writing) && now() < deadline {
            _ = cond.wait(until: Date(timeIntervalSinceNow: 0.03))
        }
        cond.unlock()
        exit(status)
    }

    func lineFailed() {
        lock.lock()
        shuttingDown = true
        let port = tapPort
        _ = logic.setLine(usable: false)
        lock.unlock()
        if let port { CGEvent.tapEnable(tap: port, enable: false) }
        pointer.close()
        syncSign()
        cond.lock()
        writerStopped = true
        queue.removeAll()
        cond.unlock()
        exit(0)  // keys.py starts a new one when the line is back
    }

    func dequeue() -> (String, Int)? {
        cond.lock()
        defer { cond.unlock() }
        if queue.isEmpty { return nil }
        writing = true
        return queue.removeFirst()
    }

    func doneWriting() {
        cond.lock(); writing = false; cond.broadcast(); cond.unlock()
    }

    func stdoutGone() -> Bool {
        var p = pollfd(fd: STDOUT_FILENO, events: Int16(POLLOUT), revents: 0)
        let r = poll(&p, 1, 0)
        if r <= 0 { return false }
        return (p.revents & Int16(POLLERR | POLLHUP | POLLNVAL)) != 0
    }

    func writeLine(_ line: String) -> Bool {
        let bytes = Array((line + "\n").utf8)
        var off = 0
        let start = now()
        while off < bytes.count {
            let elapsed = now() - start
            if elapsed > WRITE_LIMIT { return false }
            let ms = max(1, Int32(((WRITE_LIMIT - elapsed) * 1000).rounded(.up)))
            var p = pollfd(fd: STDOUT_FILENO, events: Int16(POLLOUT), revents: 0)
            let r = poll(&p, 1, ms)
            if r < 0 {
                if errno == EINTR { continue }
                return false
            }
            if r == 0 { return false }
            if p.revents & Int16(POLLERR | POLLHUP | POLLNVAL) != 0 { return false }
            if p.revents & Int16(POLLOUT) == 0 { return false }
            let n = bytes.withUnsafeBytes { raw -> Int in
                write(STDOUT_FILENO, raw.baseAddress!.advanced(by: off), bytes.count - off)
            }
            if n > 0 {
                off += n
            } else if n < 0 {
                let e = errno
                if e == EINTR || e == EAGAIN || e == EWOULDBLOCK { continue }
                return false
            } else {
                return false
            }
        }
        return now() - start <= WRITE_LIMIT
    }

    func housekeeping() {
        if stdoutGone() { lineFailed(); return }
        let secure = probes && IsSecureEventInputEnabled()
        lock.lock()
        let was = logic.switched
        let t = now()
        var lines = expire(t)
        if probes && secure != logic.secure { lines += logic.setSecure(secure) }
        if was && !logic.switched { generation += 1 }
        lines += logic.tick(t)
        enqueue(lines)
        if was != logic.switched { syncSign() }
        let want = logic.switched && !shuttingDown
        lock.unlock()
        if pointer.isGrabbed != want { syncPointer() }  // whatever missed an edge, the pointer is fixed within a tick
    }

    func checkSession() {
        lock.lock()
        let port = tapPort
        lock.unlock()
        if let port, !CFMachPortIsValid(port) || !CGEvent.tapIsEnabled(tap: port) {
            tapStopped()
            return
        }
        let sess = currentSession()
        apply { logic in
            var lines = logic.setLocked(sess.locked)
            lines += logic.setSession(sess.active)
            return lines
        }
    }

    func every(_ ms: Int, on queue: DispatchQueue, _ body: @escaping @Sendable () -> Void) {
        let timer = DispatchSource.makeTimerSource(queue: queue)
        timer.schedule(deadline: .now(), repeating: .milliseconds(ms), leeway: .milliseconds(1))
        timer.setEventHandler(handler: body)
        timers.append(timer)
        timer.resume()
    }

    func ioLoop() -> Never {
        let flags = fcntl(STDOUT_FILENO, F_GETFL, 0)
        if flags < 0 || fcntl(STDOUT_FILENO, F_SETFL, flags | O_NONBLOCK) < 0 { lineFailed() }
        while true {
            if let (line, stamp) = dequeue() {
                var send = true
                if probes && (line.hasPrefix("t ") || line.hasPrefix("k ")) {
                    // Recheck after capture, off the tap thread, before releasing any text. (What has the focus on the Mac does not matter
                    // while the keys are the Kindle's; password fields of the Mac turn secure input on, and that ends it.)
                    let secure = IsSecureEventInputEnabled()
                    lock.lock()
                    send = stamp == generation && logic.safeToSwitch && !secure
                    lock.unlock()
                }
                let ok = !send || writeLine(line)
                doneWriting()
                if !ok { lineFailed() }
                continue
            }
            cond.lock()
            if queue.isEmpty && !writerStopped {
                _ = cond.wait(until: Date(timeIntervalSinceNow: 0.05))
            }
            cond.unlock()
        }
    }

    func startIO() {
        every(12, on: DispatchQueue(label: "mackeys-house")) { [self] in housekeeping() }
        if probes {
            every(50, on: DispatchQueue(label: "mackeys-session")) { [self] in checkSession() }
        }
        let thread = Thread { [self] in self.ioLoop() }
        thread.name = "mackeys-io"
        thread.start()
    }

    /// Reads keys.py's words on stdin. With `live` (`--test --live`) it also takes made-up events (see liveEvent).
    func startControl(live: Bool) {
        let thread = Thread { [self] in
            while let raw = readLine() {
                if live && liveEvent(raw) { continue }
                control(raw)
            }
            shutdown()  // keys.py is gone: give the keys back and go
        }
        thread.name = "mackeys-control"
        thread.start()
    }

    /// `--test --live` lines on stdin, answered on stderr with swallow or pass:
    ///   down|up|repeat KEYCODE FLAGS LETTERS | flags KEYCODE FLAGS | secure|lock|sleep|session|tap 0|1
    ///   mdown|mup BUTTON | mmove DX DY [DRAGBUTTON] | wheel DY
    func liveEvent(_ raw: String) -> Bool {
        let p = raw.split(separator: " ", maxSplits: 3, omittingEmptySubsequences: false).map(String.init)
        guard !p.isEmpty else { return false }
        switch p[0] {
        case "down", "up", "repeat", "flags":
            guard p.count >= 3, let kc = Int(p[1]), let flags = parseNumber(p[2]) else { return false }
            let kk: KeyInput.Kind
            switch p[0] {
            case "down": kk = .down
            case "up": kk = .up
            case "repeat": kk = .repeatKey
            default: kk = Logic.modifierKind(keycode: kc, flags: flags, pressed: { false })
            }
            let letters = p.count > 3 && p[0] != "flags" ? p[3] : ""
            let swallow = onKey(KeyInput(kind: kk, keycode: kc, flags: flags, letters: letters, time: now()))
            complain(swallow ? "swallow" : "pass")
            return true
        case "mdown", "mup":
            guard p.count >= 2, let b = Int(p[1]) else { return false }
            complain(onMouse(MouseInput(kind: p[0] == "mdown" ? .down : .up, button: b, dx: 0, dy: 0, time: now())) ? "swallow" : "pass")
            return true
        case "mmove":
            guard p.count >= 3, let dx = Int(p[1]), let dy = Int(p[2]) else { return false }
            let b = p.count > 3 ? Int(p[3]) ?? -1 : -1
            complain(onMouse(MouseInput(kind: .move, button: b, dx: dx, dy: dy, time: now())) ? "swallow" : "pass")
            return true
        case "wheel":
            guard p.count >= 2, let dy = Int(p[1]) else { return false }
            complain(onMouse(MouseInput(kind: .wheel, button: -1, dx: 0, dy: dy, time: now())) ? "swallow" : "pass")
            return true
        case "session":
            guard p.count >= 2, let v = parseBool(p[1]) else { return false }
            apply { $0.setSession(v) }
            complain("ok")
            return true
        case "tap":
            guard p.count >= 2, let v = parseBool(p[1]) else { return false }
            apply { $0.setTap(v) }
            complain("ok")
            return true
        case "panel":
            DispatchQueue.main.async { [self] in complain(showTyping() ? "shown" : "hidden") }
            return true
        case "click":
            apply { $0.end() }
            complain("ok")
            return true
        case "disabled":
            tapStopped()
            return true
        case "walljump":
            guard p.count >= 2, let off = Double(p[1]) else { return false }
            lock.lock(); testWallOffset = off; lock.unlock()
            complain("ok")
            return true
        case "disabled-burst":
            let sem = DispatchSemaphore(value: 0)
            let grp = DispatchGroup()
            for _ in 0..<6 {
                grp.enter()
                let th = Thread { [self] in sem.wait(); tapStopped(); grp.leave() }
                th.start()
            }
            for _ in 0..<6 { sem.signal() }
            grp.wait()
            complain("ok")
            return true
        case "display", "notification", "inactive":
            guard p.count >= 2, let v = parseBool(p[1]) else { return false }
            let reason: Logic.Block = p[0] == "display" ? .display : p[0] == "inactive" ? .inactive : .notification
            apply { $0.block(reason, v) }
            complain("ok")
            return true
        case "secure", "lock", "sleep":
            guard p.count >= 2, let v = parseBool(p[1]) else { return false }
            apply { logic in p[0] == "secure" ? logic.setSecure(v) : p[0] == "lock" ? logic.setLocked(v) : logic.setAsleep(v) }
            complain("ok")
            return true
        default:
            return false
        }
    }

    func startTap() {
        let sem = DispatchSemaphore(value: 0)
        let cb: CGEventTapCallBack = { _, type, event, userInfo in
            guard let userInfo = userInfo else { return Unmanaged.passUnretained(event) }
            let rt = Unmanaged<Runtime>.fromOpaque(userInfo).takeUnretainedValue()
            return rt.onTapEvent(type: type, event: event)
        }
        let mask: CGEventMask = (1 << CGEventType.keyDown.rawValue)
            | (1 << CGEventType.keyUp.rawValue)
            | (1 << CGEventType.flagsChanged.rawValue)
            | (1 << CGEventType.leftMouseDown.rawValue) | (1 << CGEventType.leftMouseUp.rawValue) | (1 << CGEventType.leftMouseDragged.rawValue)
            | (1 << CGEventType.rightMouseDown.rawValue) | (1 << CGEventType.rightMouseUp.rawValue) | (1 << CGEventType.rightMouseDragged.rawValue)
            | (1 << CGEventType.otherMouseDown.rawValue) | (1 << CGEventType.otherMouseUp.rawValue) | (1 << CGEventType.otherMouseDragged.rawValue)
            | (1 << CGEventType.mouseMoved.rawValue) | (1 << CGEventType.scrollWheel.rawValue)
        let thread = Thread { [self] in
            guard let port = CGEvent.tapCreate(tap: .cgSessionEventTap, place: .headInsertEventTap, options: .defaultTap,
                                               eventsOfInterest: mask, callback: cb,
                                               userInfo: Unmanaged.passUnretained(self).toOpaque()) else {
                tapFailed = true
                sem.signal()
                return
            }
            guard let source = CFMachPortCreateRunLoopSource(kCFAllocatorDefault, port, 0) else {
                tapFailed = true
                sem.signal()
                return
            }
            CFRunLoopAddSource(CFRunLoopGetCurrent(), source, .commonModes)
            lock.lock()
            if !shuttingDown {
                tapPort = port
                CGEvent.tapEnable(tap: port, enable: true)
                tapFailed = !CGEvent.tapIsEnabled(tap: port)
            }
            lock.unlock()
            sem.signal()
            CFRunLoopRun()
            shutdown(3)
        }
        thread.name = "mackeys-tap"
        thread.start()
        sem.wait()
        if tapFailed {
            complain("mackeys: could not make the keyboard event tap. Give the program that runs `alpine keys` (your terminal) Accessibility permission (System Settings > Privacy & Security > Accessibility).")
            exit(3)
        }
    }

    func mouseInput(type: CGEventType, event: CGEvent) -> MouseInput? {
        let t = now()
        func delta() -> (Int, Int) {
            (Int(event.getIntegerValueField(.mouseEventDeltaX)), Int(event.getIntegerValueField(.mouseEventDeltaY)))
        }
        switch type {
        case .leftMouseDown: return MouseInput(kind: .down, button: 0, dx: 0, dy: 0, time: t)
        case .rightMouseDown: return MouseInput(kind: .down, button: 1, dx: 0, dy: 0, time: t)
        case .otherMouseDown: return MouseInput(kind: .down, button: 2, dx: 0, dy: 0, time: t)
        case .leftMouseUp: return MouseInput(kind: .up, button: 0, dx: 0, dy: 0, time: t)
        case .rightMouseUp: return MouseInput(kind: .up, button: 1, dx: 0, dy: 0, time: t)
        case .otherMouseUp: return MouseInput(kind: .up, button: 2, dx: 0, dy: 0, time: t)
        case .mouseMoved: let d = delta(); return MouseInput(kind: .move, button: -1, dx: d.0, dy: d.1, time: t)
        case .leftMouseDragged: let d = delta(); return MouseInput(kind: .move, button: 0, dx: d.0, dy: d.1, time: t)
        case .rightMouseDragged: let d = delta(); return MouseInput(kind: .move, button: 1, dx: d.0, dy: d.1, time: t)
        case .otherMouseDragged: let d = delta(); return MouseInput(kind: .move, button: 2, dx: d.0, dy: d.1, time: t)
        case .scrollWheel:
            // The event already has the Mac's direction setting in it; the line says "positive = content moves up", so the sign turns over.
            return MouseInput(kind: .wheel, button: -1, dx: 0, dy: -Int(event.getIntegerValueField(.scrollWheelEventPointDeltaAxis1)), time: t)
        default: return nil
        }
    }

    func onTapEvent(type: CGEventType, event: CGEvent) -> Unmanaged<CGEvent>? {
        if type == .tapDisabledByTimeout || type == .tapDisabledByUserInput {
            tapStopped()
            return Unmanaged.passUnretained(event)
        }
        if let m = mouseInput(type: type, event: event) {
            return onMouse(m) ? nil : Unmanaged.passUnretained(event)
        }
        guard type == .keyDown || type == .keyUp || type == .flagsChanged else { return Unmanaged.passUnretained(event) }
        let kc = Int(event.getIntegerValueField(.keyboardEventKeycode))
        let flags = event.flags.rawValue
        let kind: KeyInput.Kind
        var letters = ""
        switch type {
        case .keyDown:
            kind = event.getIntegerValueField(.keyboardEventAutorepeat) != 0 ? .repeatKey : .down
            if showTyping() && !Logic.isModifier(kc) && !Logic.isNamed(kc) {
                let chord = flags & (MASK_CONTROL | MASK_ALT | MASK_COMMAND) != 0
                letters = layouts.letters(keycode: kc, flags: flags, asciiLayout: chord)
            }
        case .keyUp:
            kind = .up
        default:
            kind = Logic.modifierKind(keycode: kc, flags: flags) { CGEventSource.keyState(.hidSystemState, key: CGKeyCode(truncatingIfNeeded: kc)) }
        }
        let swallow = onKey(KeyInput(kind: kind, keycode: kc, flags: flags, letters: letters, time: now()))
        return swallow ? nil : Unmanaged.passUnretained(event)
    }

    func installSignals() {
        for sig in [SIGINT, SIGTERM, SIGHUP, SIGTSTP] {
            signal(sig, SIG_IGN)
            let src = DispatchSource.makeSignalSource(signal: sig, queue: DispatchQueue.global())
            src.setEventHandler { [self] in shutdown() }
            src.resume()
            signalSources.append(src)
        }
    }

    func installNotifications() {
        let dc = DistributedNotificationCenter.default()
        observers.append(dc.addObserver(forName: Notification.Name("com.apple.screenIsLocked"), object: nil, queue: nil) { [self] _ in
            apply { $0.block(.notification, true) }
        })
        observers.append(dc.addObserver(forName: Notification.Name("com.apple.screenIsUnlocked"), object: nil, queue: nil) { [self] _ in
            apply { $0.block(.notification, false) }
        })
        observers.append(dc.addObserver(forName: Notification.Name(kTISNotifySelectedKeyboardInputSourceChanged as String), object: nil, queue: .main) { [self] _ in
            layouts.refresh()
        })
        let wc = NSWorkspace.shared.notificationCenter
        observers.append(wc.addObserver(forName: NSWorkspace.willSleepNotification, object: nil, queue: nil) { [self] _ in
            apply { $0.setAsleep(true) }
        })
        observers.append(wc.addObserver(forName: NSWorkspace.didWakeNotification, object: nil, queue: nil) { [self] _ in
            apply { logic in
                var out = logic.setAsleep(true)
                out += logic.setAsleep(false)
                return out
            }
        })
        observers.append(wc.addObserver(forName: NSWorkspace.screensDidSleepNotification, object: nil, queue: nil) { [self] _ in
            apply { $0.block(.display, true) }
        })
        observers.append(wc.addObserver(forName: NSWorkspace.screensDidWakeNotification, object: nil, queue: nil) { [self] _ in
            checkSession()
            apply { $0.block(.display, false) }
        })
        // An app that comes to the front on the Mac does not end it: the mouse and the keys are his on the Kindle until he says so.
        observers.append(wc.addObserver(forName: NSWorkspace.sessionDidResignActiveNotification, object: nil, queue: nil) { [self] _ in
            apply { $0.block(.inactive, true) }
        })
        observers.append(wc.addObserver(forName: NSWorkspace.sessionDidBecomeActiveNotification, object: nil, queue: nil) { [self] _ in
            apply { $0.block(.inactive, false) }
        })
    }
}

func checkAccessibility() {
    if !AXIsProcessTrusted() {
        complain("mackeys: give the program that runs `alpine keys` (your terminal) Accessibility permission (System Settings > Privacy & Security > Accessibility), then run `alpine keys` again.")
        exit(3)
    }
}

/// The real thing: the tap, the sign, the notifications.
@MainActor func runReal() -> Never {
    signal(SIGPIPE, SIG_IGN)
    var dir = [CChar](repeating: 0, count: Int(PATH_MAX))
    let size = confstr(_CS_DARWIN_USER_TEMP_DIR, &dir, dir.count)
    guard size > 0 && size <= dir.count else { exit(3) }
    takeLock(String(cString: dir) + "/mackeys.lock")
    checkAccessibility()
    let app = NSApplication.shared
    app.setActivationPolicy(.accessory)
    let pointer = Pointer.fromEnvironment(real: true)
    globalPointer = pointer
    atexit { globalPointer?.close() }
    pointer.reset()  // if an earlier run left the pointer apart from the mouse, this heals it
    startGuardian()
    let rt = Runtime(sign: Sign(), probes: true, pointer: pointer)
    rt.layouts.refresh()
    rt.installNotifications()
    rt.installSignals()
    rt.checkSession()
    rt.housekeeping()
    rt.startTap()
    rt.startIO()
    rt.startControl(live: false)
    app.run()
    exit(0)
}

/// `--test --live`: the same Runtime (threads, writer, 300 ms rule, stdin control, signals) with made-up events on stdin
/// instead of the tap, and no sign, no look at the Mac's secure input or session. It never makes an event tap.
@MainActor func runLive() -> Never {
    signal(SIGPIPE, SIG_IGN)
    let pointer = Pointer.fromEnvironment(real: false)  // never the real one
    globalPointer = pointer
    atexit { globalPointer?.close() }
    if case .log = pointer.mode { startGuardian() }  // dry: it only writes its words to the log
    let rt = Runtime(sign: nil, probes: false, pointer: pointer)
    rt.installSignals()
    rt.startIO()
    rt.startControl(live: true)
    dispatchMain()
}

/// `--probe`: makes the same kind of tap as the real one, but its callback passes every event and never reads, keeps or
/// sends one. Half a second, then it lets go. Run by hand once, to see that the permission is right: it cannot take a key.
func runProbe() -> Never {
    checkAccessibility()
    final class Count: @unchecked Sendable { var n = 0 }
    let count = Count()
    let cb: CGEventTapCallBack = { _, _, event, info in
        if let info = info { Unmanaged<Count>.fromOpaque(info).takeUnretainedValue().n += 1 }
        return Unmanaged.passUnretained(event)
    }
    let mask: CGEventMask = (1 << CGEventType.keyDown.rawValue) | (1 << CGEventType.keyUp.rawValue) | (1 << CGEventType.flagsChanged.rawValue)
    guard let port = CGEvent.tapCreate(tap: .cgSessionEventTap, place: .headInsertEventTap, options: .defaultTap, eventsOfInterest: mask,
                                       callback: cb, userInfo: Unmanaged.passUnretained(count).toOpaque()) else {
        complain("probe: the event tap could not be made (no permission for this program's terminal?)")
        exit(3)
    }
    let source = CFMachPortCreateRunLoopSource(kCFAllocatorDefault, port, 0)
    CFRunLoopAddSource(CFRunLoopGetCurrent(), source, .commonModes)
    CGEvent.tapEnable(tap: port, enable: true)
    CFRunLoopRunInMode(.defaultMode, 0.5, false)
    CGEvent.tapEnable(tap: port, enable: false)
    print("probe: the tap was made and passed \(count.n) key events; it swallowed none")
    exit(0)
}

let arguments = Array(CommandLine.arguments.dropFirst())
if arguments.count == 4 && arguments.prefix(3) == ["--test", "--live", "--lock"] {
    takeLock(arguments[3])
    MainActor.assumeIsolated { runLive() }
}
if arguments == ["--test"] { exit(runTest()) }
if arguments == ["--test", "--live"] { MainActor.assumeIsolated { runLive() } }
if arguments == ["--probe"] { runProbe() }
if arguments == ["--guard"] { runGuard() }
if arguments == ["--release"] { Pointer.fromEnvironment(real: true).reset(); exit(0) }
if arguments.isEmpty { MainActor.assumeIsolated { runReal() } }
complain("use: mackeys [--test [--live] | --probe | --release]")
exit(2)
