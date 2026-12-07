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
        ScrollView {
            VStack(alignment: .leading, spacing: 24) {
                Block("Data") {
                    if let p = store.payload {
                        Fact("Data through", "\(p.dataAsOf.season) week \(p.dataAsOf.week)")
                        if let gap = p.dataGapNote {
                            Text(gap).font(.footnote).foregroundColor(.readableAttention)
                        }
                        Fact("Snapshot made", Readable.date(p.generatedUtc))
                        if let audit = p.auditAsOf { Fact("Calibration audit", Readable.date(audit)) }
                    }
                    Fact("Signature", trustText)
                    // Required attribution, shown even if a snapshot omitted it (ADR-0007).
                    Text(store.payload?.attribution ?? "Data: nflverse (CC-BY-4.0)").font(.footnote)
                }
                DisclosureGroup("Calibration status by stat") {
                    VStack(alignment: .leading, spacing: 12) {
                        ForEach(statLabels, id: \.0) { stat, label, reason in
                            VStack(alignment: .leading, spacing: 2) {
                                Text("\(stat): \(label)").font(.subheadline).bold()
                                if let r = reason {
                                    Text(r).font(.footnote).foregroundColor(.readableSecondary)
                                }
                            }
                        }
                    }
                    .padding(.top, 8)
                }
                .font(.headline)
                Block("How to read it") {
                    Text(store.payload?.honesty ?? "Distributions, not picks.").font(.footnote)
                    Text("Lines marked illustrative come from the player's recent games, not a sportsbook. Prop Desk takes no bets and links to no sportsbook.")
                        .font(.footnote)
                }
                Block("Help") {
                    Text("Gambling problem? Call 1-800-GAMBLER.").font(.footnote)
                }
                Block("About") {
                    Fact("Product", "Prop Desk (NFL)")
                    Fact("Version", "0.1.0")
                }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding()
        }
        // Method has dense, multi-line footnotes; reserve the full iOS 26 glass-and-shadow
        // footprint so the last visible lines are never dimmed beneath it.
        .padding(.bottom, 180)
        .navigationTitle("Method")
    }
}

/// A titled section on a plain scrolling page (not a List: List rows produced false
/// "font size cannot change" audit reports, I4).
struct Block<Content: View>: View {
    let title: String
    @ViewBuilder let content: Content
    init(_ title: String, @ViewBuilder content: () -> Content) {
        self.title = title
        self.content = content()
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text(title).font(.headline).accessibilityAddTraits(.isHeader)
            content
        }
    }
}

/// Label above value, so long values (timestamps, key ids) wrap at every text size instead of
/// truncating beside the label (Dynamic Type audit, I4).
struct Fact: View {
    let label: String
    let value: String
    init(_ label: String, _ value: String) { self.label = label; self.value = value }

    var body: some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(label).font(.subheadline).foregroundColor(.readableSecondary)
            Text(value).font(.body)
        }
        .accessibilityElement(children: .combine)
    }
}
