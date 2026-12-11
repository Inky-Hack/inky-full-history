import InkyCore
import SwiftUI

/// The notch's content for one frame, whichever variant.
struct NotchRootView: View {
    let f: NotchFrame
    var body: some View {
        switch f.variant {
        case .island: IslandView(f: f)
        case .ink: InkView(f: f)
        case .peek: PeekView(f: f)
        }
    }
}

/// The live panel's content: redraws whenever the model publishes a frame.
struct NotchLiveView: View {
    let model: NotchModel
    var body: some View { NotchRootView(f: model.frame) }
}

/// Plays the scripted showcase into a NotchModel: polls the script every 250 ms (like /state)
/// through a real NotchDirector, and feeds the synthetic mic level.
@MainActor
final class ShowcaseDriver {
    private var director = NotchDirector()
    private var lastPoll = -1.0
    var pollEvery = 0.25

    func update(_ model: NotchModel, at t: Double, hover: Bool = false) {
        let m = Showcase.moment(at: t)
        model.micLevel = m.mic
        guard t - lastPoll >= pollEvery || lastPoll < 0 else { return }
        lastPoll = t
        let sc = director.scene(NotchInput(state: m.state, serverDown: m.serverDown, listening: m.listening,
                                           lookX: m.lookX, hover: hover, now: t))
        model.apply(sc)
    }
}
