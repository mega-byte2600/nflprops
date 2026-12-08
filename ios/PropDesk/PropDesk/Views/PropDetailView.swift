import SwiftUI

/// "How likely is the over, and how sure is the model?" Answer first, then the 20-dot
/// picture, then trust, then context, then one limits sentence (ADR-0008).
struct PropDetailView: View {
    let prop: Prop
    @EnvironmentObject var store: SnapshotStore

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 20) {
                header
                answer
                picture
                trust
                context
                Text("A distribution, not a pick. It assumes \(prop.player) plays. See the Method tab for how this works.")
                    .font(.footnote).foregroundColor(.readableSecondary)
                    .fixedSize(horizontal: false, vertical: true)
            }
            .padding()
        }
        .navigationTitle(prop.statLabel)
        .accessibilityIdentifier("prop-detail-screen")
        .navigationBarTitleDisplayMode(.inline)
        .toolbar(.hidden, for: .tabBar)       // detail gets the full screen (pushed view)
    }

    private var header: some View {
        VStack(alignment: .leading, spacing: 4) {
            Text(prop.player).font(.title2).bold()
            if prop.team != nil {
                Text("\(prop.matchup) · \(prop.dayLabel)")
                    .font(.subheadline).foregroundColor(.readableSecondary)
            }
            Text("Line \(String(format: "%.1f", prop.line)) \(prop.statLabel)\(prop.isIllustrativeLine ? " · illustrative, not a sportsbook line" : "")")
                .font(.subheadline).foregroundColor(.readableSecondary)
                .fixedSize(horizontal: false, vertical: true)
        }
    }

    @ViewBuilder private var answer: some View {
        if let n = prop.overInTwenty {
            VStack(alignment: .leading, spacing: 4) {
                Text("About \(n) in 20 games go over")
                    .font(.title3).bold()
                    .fixedSize(horizontal: false, vertical: true)
                Text("Model probability \(prop.pOverPercent)")
                    .font(.subheadline).foregroundColor(.readableSecondary)
                    .fixedSize(horizontal: false, vertical: true)
                    .accessibilityLabel("Model probability \(prop.pOverPercent.replacingOccurrences(of: "%", with: " percent"))")
            }
        } else {
            VStack(alignment: .leading, spacing: 4) {
                Text("No probability shown").font(.title3).bold()
                Text("This stat has not passed the calibration check yet. The picture below shows the likely range only.")
                    .font(.subheadline).foregroundColor(.readableSecondary)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
    }

    private var picture: some View {
        VStack(alignment: .leading, spacing: 8) {
            QuantileDotplot(quantiles: prop.quantiles20, line: prop.line)
            Text("Each dot is 1 of 20 likely outcomes. Filled dots are over the line; hollow dots are not. \(prop.dotsOver) of 20 are over.")
                .font(.footnote).foregroundColor(.readableSecondary)
                .fixedSize(horizontal: false, vertical: true)
        }
    }

    private var trust: some View {
        VStack(alignment: .leading, spacing: 4) {
            Text("How sure: \(prop.label)").font(.headline)
            if let reason = prop.labelReason {
                Text(reason).font(.footnote).foregroundColor(.readableSecondary)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
    }

    private var context: some View {
        VStack(alignment: .leading, spacing: 6) {
            row("Middle outcome", String(format: "%.0f", prop.median))
            row("Typical range (10th–90th)", "\(String(format: "%.0f", prop.q10))–\(String(format: "%.0f", prop.q90))")
            if let p = store.payload { row("Data", p.dataAsOf.display) }
        }
    }

    private func row(_ label: String, _ value: String) -> some View {
        HStack(alignment: .firstTextBaseline) {
            Text(label).font(.subheadline).foregroundColor(.readableSecondary)
            Spacer(minLength: 8)
            Text(value).font(.subheadline).bold().multilineTextAlignment(.trailing)
        }
    }
}
