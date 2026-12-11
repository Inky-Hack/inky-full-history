import AVFoundation
import AppKit
import Carbon.HIToolbox
import InkyCore

/// A global hold-to-talk hotkey. Carbon's RegisterEventHotKey reports both press and release
/// and needs no Input Monitoring permission.
@MainActor
final class HotKey {
    private var ref: EventHotKeyRef?
    private var handler: EventHandlerRef?
    private(set) var display = ""
    var onPress: (() -> Void)?
    var onRelease: (() -> Void)?

    /// Tries ⌥Space, then ⌃⌥Space. Returns false if both are taken.
    func register() -> Bool {
        var types = [EventTypeSpec(eventClass: OSType(kEventClassKeyboard), eventKind: UInt32(kEventHotKeyPressed)),
                     EventTypeSpec(eventClass: OSType(kEventClassKeyboard), eventKind: UInt32(kEventHotKeyReleased))]
        let me = Unmanaged.passUnretained(self).toOpaque()
        let status = InstallEventHandler(GetApplicationEventTarget(), { _, event, user in
            guard let event, let user else { return OSStatus(eventNotHandledErr) }
            let kind = GetEventKind(event)
            let hk = Unmanaged<HotKey>.fromOpaque(user).takeUnretainedValue()
            MainActor.assumeIsolated {
                if kind == UInt32(kEventHotKeyPressed) { hk.onPress?() }
                if kind == UInt32(kEventHotKeyReleased) { hk.onRelease?() }
            }
            return noErr
        }, 2, &types, me, &handler)
        guard status == noErr else { Log.info("ptt: InstallEventHandler failed \(status)"); return false }

        let id = EventHotKeyID(signature: OSType(0x494E_4B59), id: 1)      // 'INKY'
        for (mods, name) in [(optionKey, "⌥Space"), (controlKey | optionKey, "⌃⌥Space")] {
            var r: EventHotKeyRef?
            let err = RegisterEventHotKey(UInt32(kVK_Space), UInt32(mods), id, GetApplicationEventTarget(), 0, &r)
            if err == noErr, let r {
                ref = r
                display = name
                Log.info("ptt: hold \(name) to talk")
                return true
            }
            Log.info("ptt: \(name) unavailable (\(err))")
        }
        return false
    }

    func unregister() {
        if let ref { UnregisterEventHotKey(ref) }
        if let handler { RemoveEventHandler(handler) }
        ref = nil
        handler = nil
    }
}

/// Collects mono float samples from the audio thread.
final class SampleSink: @unchecked Sendable {
    private let lock = NSLock()
    private var samples: [Float] = []
    private var rms: Float = 0

    /// Loudness of the latest buffer, 0...1 (for the notch's waveform).
    var level: Double {
        lock.lock(); defer { lock.unlock() }
        return Double(min(1, max(0, (20 * log10(max(rms, 1e-5)) + 50) / 40)))   // -50 dB...-10 dB
    }

    func append(_ buf: AVAudioPCMBuffer) {
        guard let ch = buf.floatChannelData else { return }
        let n = Int(buf.frameLength), channels = Int(buf.format.channelCount)
        var mono = [Float](repeating: 0, count: n)
        for c in 0..<channels {
            let p = ch[c]
            for i in 0..<n { mono[i] += p[i] }
        }
        if channels > 1 { for i in 0..<n { mono[i] /= Float(channels) } }
        var sum: Float = 0
        for v in mono { sum += v * v }
        let r = n > 0 ? (sum / Float(n)).squareRoot() : 0
        lock.lock(); samples.append(contentsOf: mono); rms = r; lock.unlock()
    }

    func take() -> [Float] {
        lock.lock(); defer { lock.unlock() }
        let s = samples
        samples = []
        return s
    }

    /// Built outside any actor so the audio thread never trips an isolation check.
    nonisolated static func tap(_ sink: SampleSink) -> AVAudioNodeTapBlock {
        { buf, _ in sink.append(buf) }
    }
}

/// Hold the hotkey: record. Release: 16 kHz mono 16-bit WAV -> POST /talk (multipart `audio`).
@MainActor
final class PushToTalk {
    enum State: Equatable { case idle, listening, sending, needsPermission, denied, unavailable }

    let hotKey = HotKey()
    private let talkURL: URL
    private var engine: AVAudioEngine?
    private let sink = SampleSink()
    private var sampleRate: Double = 48_000
    private var pressedAt: Date?
    private(set) var state: State = .idle { didSet { if state != oldValue { onState?(state) } } }
    var onState: ((State) -> Void)?
    var onResult: ((_ heard: String, _ reply: String) -> Void)?
    private(set) var lastHeard = ""
    /// Live input level while listening, 0...1.
    var micLevel: Double { state == .listening ? sink.level : 0 }

    init(baseURL: URL) { talkURL = baseURL.appendingPathComponent("talk") }

    func start() {
        hotKey.onPress = { [weak self] in self?.press() }
        hotKey.onRelease = { [weak self] in self?.release() }
        if !hotKey.register() { state = .unavailable }
    }

    func stop() {
        hotKey.unregister()
        stopEngine()
    }

    private func press() {
        guard engine == nil else { return }
        switch AVCaptureDevice.authorizationStatus(for: .audio) {
        case .authorized:
            break
        case .notDetermined:
            state = .needsPermission
            AVCaptureDevice.requestAccess(for: .audio) { ok in
                Task { @MainActor [weak self] in self?.state = ok ? .idle : .denied }
            }
            return
        default:
            state = .denied
            return
        }
        let e = AVAudioEngine()
        let input = e.inputNode
        let format = input.outputFormat(forBus: 0)
        guard format.sampleRate > 0, format.channelCount > 0 else {
            Log.info("ptt: no input device")
            return
        }
        sampleRate = format.sampleRate
        _ = sink.take()
        input.installTap(onBus: 0, bufferSize: 4096, format: format, block: SampleSink.tap(sink))
        do {
            try e.start()
        } catch {
            input.removeTap(onBus: 0)
            Log.info("ptt: mic start failed: \(error)")
            return
        }
        engine = e
        pressedAt = Date()
        state = .listening
    }

    private func release() {
        guard engine != nil, let t0 = pressedAt else { return }
        stopEngine()
        let held = Date().timeIntervalSince(t0)
        let samples = sink.take()
        pressedAt = nil
        if held < 0.3 || samples.isEmpty {
            state = .idle
            return
        }
        let wav = WAV.encode(pcm16: WAV.pcm16(Self.to16k(samples, rate: sampleRate)))
        state = .sending
        Log.info(String(format: "ptt: %.1f s, %d bytes WAV -> /talk", held, wav.count))
        Task { await upload(wav) }
    }

    private func stopEngine() {
        guard let e = engine else { return }
        e.inputNode.removeTap(onBus: 0)
        e.stop()
        engine = nil
    }

    /// AVAudioConverter (proper filtering); the pure resampler if that fails.
    nonisolated static func to16k(_ x: [Float], rate: Double) -> [Float] {
        let target = Double(WAV.targetRate)
        guard let src = AVAudioFormat(commonFormat: .pcmFormatFloat32, sampleRate: rate, channels: 1, interleaved: false),
              let dst = AVAudioFormat(commonFormat: .pcmFormatFloat32, sampleRate: target, channels: 1, interleaved: false),
              let conv = AVAudioConverter(from: src, to: dst),
              let inBuf = AVAudioPCMBuffer(pcmFormat: src, frameCapacity: AVAudioFrameCount(x.count)),
              let outBuf = AVAudioPCMBuffer(pcmFormat: dst, frameCapacity: AVAudioFrameCount(Double(x.count) * target / rate) + 1024)
        else { return WAV.resample(x, from: rate, to: target) }
        inBuf.frameLength = AVAudioFrameCount(x.count)
        x.withUnsafeBufferPointer { inBuf.floatChannelData![0].update(from: $0.baseAddress!, count: x.count) }
        let feed = OneShotFeed(inBuf)
        var err: NSError?
        let status = conv.convert(to: outBuf, error: &err) { _, outStatus in feed.next(outStatus) }
        guard status != .error, outBuf.frameLength > 0, let ch = outBuf.floatChannelData else {
            return WAV.resample(x, from: rate, to: target)
        }
        return Array(UnsafeBufferPointer(start: ch[0], count: Int(outBuf.frameLength)))
    }

    /// Hands the converter the whole recording once, then end-of-stream. Used synchronously.
    private final class OneShotFeed: @unchecked Sendable {
        private var buffer: AVAudioPCMBuffer?
        init(_ b: AVAudioPCMBuffer) { buffer = b }
        func next(_ status: UnsafeMutablePointer<AVAudioConverterInputStatus>) -> AVAudioBuffer? {
            guard let b = buffer else { status.pointee = .endOfStream; return nil }
            buffer = nil
            status.pointee = .haveData
            return b
        }
    }

    nonisolated static func talkRequest(_ talkURL: URL, wav: Data) -> URLRequest {
        let boundary = "InkyBoundary\(UUID().uuidString)"
        var req = URLRequest(url: talkURL)
        req.httpMethod = "POST"
        req.timeoutInterval = 60
        req.setValue("multipart/form-data; boundary=\(boundary)", forHTTPHeaderField: "Content-Type")
        req.httpBody = Multipart.body(field: "audio", filename: "audio.wav", contentType: "audio/wav", data: wav,
                                      boundary: boundary)
        return req
    }

    /// The release path minus the microphone: 48 kHz float -> to16k -> WAV -> multipart POST.
    nonisolated static func selfTest(baseURL: URL) -> Bool {
        let rate = 48_000.0
        let x = (0..<Int(rate * 1.2)).map { Float(0.3 * sin(2 * Double.pi * 220 * Double($0) / rate)) }
        let pcm = to16k(x, rate: rate)
        let wav = WAV.encode(pcm16: WAV.pcm16(pcm))
        print("selftest: \(x.count) samples @48k -> \(pcm.count) @16k, WAV \(wav.count) bytes")
        let req = talkRequest(baseURL.appendingPathComponent("talk"), wav: wav)
        let done = DispatchSemaphore(value: 0)
        let result = SelfTestResult()
        URLSession.shared.dataTask(with: req) { data, resp, err in
            result.code = (resp as? HTTPURLResponse)?.statusCode ?? 0
            result.body = data.map { String(decoding: $0, as: UTF8.self) } ?? (err?.localizedDescription ?? "")
            done.signal()
        }.resume()
        _ = done.wait(timeout: .now() + 30)
        print("selftest: HTTP \(result.code) \(result.body)")
        return result.code == 200 && result.body.contains("\"heard\"")
    }

    private final class SelfTestResult: @unchecked Sendable { var code = 0; var body = "" }

    private func upload(_ wav: Data) async {
        let req = Self.talkRequest(talkURL, wav: wav)
        do {
            let (data, resp) = try await URLSession.shared.data(for: req)
            let o = (try? JSONSerialization.jsonObject(with: data) as? [String: Any]) ?? [:]
            let heard = o["heard"] as? String ?? ""
            let reply = o["reply"] as? String ?? ""
            lastHeard = heard
            Log.info("ptt: HTTP \((resp as? HTTPURLResponse)?.statusCode ?? 0) heard \"\(heard)\" -> \"\(reply)\"")
            onResult?(heard, reply)
        } catch {
            Log.info("ptt: /talk failed: \(error.localizedDescription)")
        }
        state = .idle
    }
}
