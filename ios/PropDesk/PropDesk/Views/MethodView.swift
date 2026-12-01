import SwiftUI

/// Tab 3. "Can I trust this, and how fresh is it?" Method, limits, credit and help.
struct MethodView: View {
    @EnvironmentObject var store: SnapshotStore

    private var trustText: String {
        switch store.trust {
        case .verified(let keyId): return "Verified (key \(keyId))"
        case .unsignedPreview: return "Unsigned preview (development build)"
        case .unavailable: return "Not available"
        }
    }

    /// One row per stat with the label the calibration audit gave it.
    private var statLabels: [(String, String, String?)] {
        var seen: [String: Prop] = [:]
        for p in store.props where seen[p.stat] == nil { seen[p.stat] = p }
        return seen.values.sorted { $0.stat < $1.stat }.map { ($0.statLabel, $0.label, $0.labelReason) }
    }

    var body: some View {
        List {
            Section("Data") {
                if let p = store.payload {
                    LabeledContent("Data through", value: "\(p.dataAsOf.season) week \(p.dataAsOf.week)")
                    if let gap = p.dataGapNote {
                        Text(gap).font(.footnote).foregroundColor(.orange)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                    LabeledContent("Snapshot", value: p.generatedUtc)
                    if let audit = p.auditAsOf { LabeledContent("Calibration audit", value: audit) }
                }
                LabeledContent("Signature", value: trustText)
                // Required attribution, shown even if a snapshot omitted it (ADR-0007).
                Text(store.payload?.attribution ?? "Data: nflverse (CC-BY-4.0)").font(.footnote)
                    .fixedSize(horizontal: false, vertical: true)
            }
            Section("How sure the model is, by stat") {
                ForEach(statLabels, id: \.0) { stat, label, reason in
                    VStack(alignment: .leading, spacing: 2) {
                        Text("\(stat): \(label)").font(.subheadline).bold()
                        if let r = reason {
                            Text(r).font(.footnote).foregroundColor(.secondary)
                                .fixedSize(horizontal: false, vertical: true)
                        }
                    }
                }
            }
            Section("How to read it") {
                Text(store.payload?.honesty ?? "Distributions, not picks.")
                    .font(.footnote).fixedSize(horizontal: false, vertical: true)
                Text("Lines marked illustrative come from the player's recent games, not a sportsbook. Prop Desk takes no bets and links to no sportsbook.")
                    .font(.footnote).fixedSize(horizontal: false, vertical: true)
            }
            Section("Help") {
                Text("Gambling problem? Call 1-800-GAMBLER.").font(.footnote)
            }
            Section("About") {
                LabeledContent("Product", value: "Prop Desk (NFL)")
                LabeledContent("Version", value: "0.1.0")
            }
        }
        .navigationTitle("Method")
    }
}
