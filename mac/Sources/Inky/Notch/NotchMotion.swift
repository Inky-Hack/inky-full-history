import Foundation

/// A spring in the same terms as SwiftUI's `.spring(response:dampingFraction:)`.
///
/// The notch runs its own springs instead of SwiftUI implicit animations so that every frame is
/// a pure function of the clock: the live panel, the offscreen renders and the MP4s all move
/// identically, targets can change mid-flight without a jump (position and velocity carry over),
/// and an "anticipation" is just a velocity kick against the direction of travel.
struct SpringSpec: Equatable, Sendable {
    var response: Double
    var damping: Double

    static let morph = SpringSpec(response: 0.5, damping: 0.72)        // expand: a little overshoot
    static let collapse = SpringSpec(response: 0.38, damping: 0.92)    // fold back: quick, no bounce
    static let snappy = SpringSpec(response: 0.3, damping: 0.8)
    static let soft = SpringSpec(response: 0.7, damping: 1)
    static let thud = SpringSpec(response: 0.62, damping: 0.48)        // level 3 landing
    static let wobble = SpringSpec(response: 0.9, damping: 0.35)
    static let gentle = SpringSpec(response: 0.9, damping: 0.95)
    static let reduced = SpringSpec(response: 0.28, damping: 1)        // Reduce Motion

    var stiffness: Double { let w = 2 * .pi / max(response, 0.01); return w * w }
    var friction: Double { 4 * .pi * damping / max(response, 0.01) }
}

struct SpringValue: Sendable {
    var value: Double
    var velocity: Double = 0
    var target: Double
    var spec: SpringSpec

    init(_ v: Double, spec: SpringSpec = .morph) { value = v; target = v; self.spec = spec }

    mutating func step(_ dt: Double) {
        var left = dt
        let k = spec.stiffness, c = spec.friction
        while left > 1e-9 {
            let h = min(left, 1.0 / 600)                                  // semi-implicit Euler, stable
            let a = -k * (value - target) - c * velocity
            velocity += a * h
            value += velocity * h
            left -= h
        }
        if settled { value = target; velocity = 0 }
    }

    var settled: Bool {
        let scale = max(1, abs(target) * 0.002)
        return abs(value - target) < 0.004 * scale && abs(velocity) < 0.02 * scale
    }
}

/// Named springs. Unknown keys start at rest on their first target (no animation from zero).
struct MotionBank: Sendable {
    private(set) var springs: [String: SpringValue] = [:]

    mutating func set(_ key: String, _ target: Double, _ spec: SpringSpec, from start: Double? = nil) {
        if var s = springs[key] {
            s.target = target
            s.spec = spec
            springs[key] = s
        } else {
            var s = SpringValue(start ?? target, spec: spec)
            s.target = target
            springs[key] = s
        }
    }

    /// Add velocity (units per second): anticipation, a shake, a thud.
    mutating func kick(_ key: String, _ v: Double) { springs[key]?.velocity += v }

    mutating func jump(_ key: String, to v: Double) {
        springs[key]?.value = v
        springs[key]?.velocity = 0
    }

    mutating func step(_ dt: Double) {
        for k in springs.keys { springs[k]!.step(dt) }
    }

    var settled: Bool { springs.values.allSatisfy(\.settled) }

    subscript(_ key: String) -> Double { springs[key]?.value ?? 0 }
    func target(_ key: String) -> Double { springs[key]?.target ?? 0 }
    var values: [String: Double] { springs.mapValues(\.value) }
}

/// Ease helpers for keyframed one-shots (shake, hop, thud).
enum Ease {
    static func clamp(_ x: Double, _ a: Double = 0, _ b: Double = 1) -> Double { max(a, min(b, x)) }
    static func smooth(_ x: Double) -> Double { let t = clamp(x); return t * t * (3 - 2 * t) }
    static func outCubic(_ x: Double) -> Double { let t = 1 - clamp(x); return 1 - t * t * t }
    static func inCubic(_ x: Double) -> Double { let t = clamp(x); return t * t * t }
    /// A decaying shake: sin with an envelope, `cycles` over `dur` seconds.
    static func shake(_ age: Double, dur: Double, cycles: Double) -> Double {
        guard age >= 0, age < dur else { return 0 }
        let p = age / dur
        return sin(p * cycles * 2 * .pi) * pow(1 - p, 1.6)
    }
    /// Deterministic noise in -1...1.
    static func hash(_ i: Int) -> Double {
        var x = UInt64(bitPattern: Int64(i)) &* 0x9E37_79B9_7F4A_7C15
        x ^= x >> 31; x &*= 0xBF58_476D_1CE4_E5B9; x ^= x >> 29
        return Double(x % 10_000) / 5_000 - 1
    }
}
