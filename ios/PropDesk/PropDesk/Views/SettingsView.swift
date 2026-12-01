import SwiftUI

/// Method and limits: where the data comes from, how fresh it is, and how it is verified.
struct SettingsView: View {
    @EnvironmentObject var store: SnapshotStore

    private var trustText: String {
        switch store.trust {
        case .verified(let keyId): return "Verified (key \(keyId))"
        case .unsignedPreview: return "Unsigned preview (development build)"
        case .unavailable: return "Not available"
        }
    }

    var body: some View {
        List {
            Section("Data") {
                if let p = store.payload {
                    LabeledContent("Data through", value: "\(p.dataAsOf.season) week \(p.dataAsOf.week)")
                    LabeledContent("Snapshot", value: p.generatedUtc)
                    if let gap = p.dataGapNote {
                        Text(gap).font(.footnote).foregroundColor(.orange)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                    if let audit = p.auditAsOf {
                        LabeledContent("Calibration audit", value: audit)
                    }
                }
                // Required attribution, shown even if a snapshot omitted it (ADR-0007).
                Text(store.payload?.attribution ?? "Data: nflverse (CC-BY-4.0)").font(.footnote)
                LabeledContent("Signature", value: trustText)
            }
            Section("How to read it") {
                Text(store.payload?.honesty ?? "Distributions, not picks.")
                    .font(.footnote)
                    .fixedSize(horizontal: false, vertical: true)
                Text("Lines marked illustrative come from the player's recent games, not a sportsbook. Prop Desk takes no bets and links to no sportsbook.")
                    .font(.footnote)
                    .fixedSize(horizontal: false, vertical: true)
            }
            Section("Help") {
                Text("Gambling problem? Call 1-800-GAMBLER.")
                    .font(.footnote)
            }
            Section("About") {
                LabeledContent("Product", value: "Prop Desk (NFL)")
                LabeledContent("Version", value: "0.1.0")
            }
        }
        .navigationTitle("Method")
    }
}
