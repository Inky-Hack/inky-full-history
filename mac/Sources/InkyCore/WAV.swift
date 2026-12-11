import Foundation

/// 16-bit PCM WAV, the only format Lemonade's Whisper accepts.
public enum WAV {
    public static let targetRate = 16_000

    /// A canonical 44-byte RIFF/WAVE header followed by little-endian samples.
    public static func encode(pcm16 samples: [Int16], sampleRate: Int = targetRate, channels: Int = 1) -> Data {
        let bytesPerSample = 2
        let dataBytes = samples.count * bytesPerSample
        var d = Data(capacity: 44 + dataBytes)
        func u32(_ v: UInt32) { withUnsafeBytes(of: v.littleEndian) { d.append(contentsOf: $0) } }
        func u16(_ v: UInt16) { withUnsafeBytes(of: v.littleEndian) { d.append(contentsOf: $0) } }
        d.append(contentsOf: Array("RIFF".utf8)); u32(UInt32(36 + dataBytes))
        d.append(contentsOf: Array("WAVE".utf8))
        d.append(contentsOf: Array("fmt ".utf8)); u32(16)
        u16(1)                                                   // PCM
        u16(UInt16(channels))
        u32(UInt32(sampleRate))
        u32(UInt32(sampleRate * channels * bytesPerSample))      // byte rate
        u16(UInt16(channels * bytesPerSample))                   // block align
        u16(16)                                                  // bits per sample
        d.append(contentsOf: Array("data".utf8)); u32(UInt32(dataBytes))
        samples.withUnsafeBufferPointer { buf in
            for s in buf { withUnsafeBytes(of: s.littleEndian) { d.append(contentsOf: $0) } }
        }
        return d
    }

    /// Float [-1, 1] -> Int16, clipped.
    public static func pcm16(_ x: [Float]) -> [Int16] {
        x.map { v in
            let c = max(-1, min(1, v.isFinite ? v : 0))
            return Int16((c * 32767).rounded())
        }
    }

    /// Fallback resampler (the app prefers AVAudioConverter): a short box low-pass when
    /// downsampling, then linear interpolation. Good enough for speech-to-text.
    public static func resample(_ x: [Float], from src: Double, to dst: Double) -> [Float] {
        guard !x.isEmpty, src > 0, dst > 0 else { return [] }
        if abs(src - dst) < 0.5 { return x }
        var input = x
        let ratio = src / dst
        if ratio > 1.5 {
            let w = Int(ratio.rounded(.down))
            var acc: Float = 0
            var out = [Float](repeating: 0, count: x.count)
            for i in 0..<x.count {
                acc += x[i]
                if i >= w { acc -= x[i - w] }
                out[i] = acc / Float(min(i + 1, w))
            }
            input = out
        }
        let n = Int((Double(x.count) / ratio).rounded(.down))
        var out = [Float](repeating: 0, count: n)
        for i in 0..<n {
            let p = Double(i) * ratio
            let j = Int(p)
            let f = Float(p - Double(j))
            let a = input[min(j, input.count - 1)]
            let b = input[min(j + 1, input.count - 1)]
            out[i] = a + (b - a) * f
        }
        return out
    }
}

/// multipart/form-data with one file field, as FastAPI's UploadFile expects.
public enum Multipart {
    public static func body(field: String, filename: String, contentType: String, data: Data,
                            boundary: String) -> Data {
        var d = Data()
        d.append(Data("--\(boundary)\r\n".utf8))
        d.append(Data("Content-Disposition: form-data; name=\"\(field)\"; filename=\"\(filename)\"\r\n".utf8))
        d.append(Data("Content-Type: \(contentType)\r\n\r\n".utf8))
        d.append(data)
        d.append(Data("\r\n--\(boundary)--\r\n".utf8))
        return d
    }
}
