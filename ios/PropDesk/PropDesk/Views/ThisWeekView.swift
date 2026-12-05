import SwiftUI

/// Tab 1. "What's on this week's slate, and what does the model expect?"
/// Props grouped by game, never ranked by probability (ADR-0005, ADR-0008).
struct ThisWeekView: View {
    @EnvironmentObject var store: SnapshotStore

    var body: some View {
        VStack(spacing: 0) {
            if let err = store.loadError {
                StateMessage(title: "No data to show", detail: err)
            } else if store.props.isEmpty {
                StateMessage(title: "No props this week",
                             detail: "Check back after the next data update.")
            } else {
                StatusLine()
                List {
                    ForEach(store.games, id: \.key) { game in
                        Section(header: Text(game.title)) {
                            ForEach(game.props) { prop in
                                NavigationLink(value: prop) { PropRow(prop: prop) }
                                    .accessibilityIdentifier("prop-row-\(prop.id)")
                            }
                        }
                    }
                }
                .listStyle(.insetGrouped)
                // The iOS 26 floating tab bar overlays (and dims) scroll content rather than
                // reserving its full visual height. Keep rows outside that glass region.
                .padding(.bottom, 96)
            }
        }
        .navigationTitle("This Week")
        .navigationDestination(for: Prop.self) { PropDetailView(prop: $0) }
    }
}

/// Freshness and provenance, always visible (Nielsen #1; ADR-0008).
struct StatusLine: View {
    @EnvironmentObject var store: SnapshotStore

    var body: some View {
        HStack(spacing: 6) {
            if let p = store.payload { Text(p.dataAsOf.display) }
            if store.trust == .unsignedPreview {
                Text("· Unsigned preview").foregroundColor(.readableAttention)
            }
            Spacer()
        }
        .font(.footnote)
        .foregroundColor(.readableSecondary)
        .padding(.horizontal)
        .padding(.vertical, 6)
        .accessibilityElement(children: .combine)
    }
}

struct StateMessage: View {
    let title: String
    let detail: String

    var body: some View {
        VStack(spacing: 8) {
            Text(title).font(.headline)
            Text(detail).font(.footnote).foregroundColor(.readableSecondary)
                .multilineTextAlignment(.center)
                .fixedSize(horizontal: false, vertical: true)
        }
        .padding()
        .frame(maxWidth: .infinity, maxHeight: .infinity)
    }
}

/// One row: who, which line, and the answer as a natural frequency (Gigerenzer & Hoffrage).
struct PropRow: View {
    let prop: Prop

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            Text(prop.player).font(.headline)
            Text("Over \(String(format: "%.1f", prop.line)) \(prop.statLabel)")
                .font(.subheadline).foregroundColor(.readableSecondary)
            if let n = prop.overInTwenty {
                Text("About \(n) in 20 games go over")
                    .font(.body).bold()
                    .fixedSize(horizontal: false, vertical: true)
            } else {
                Text("No probability: experimental stat")
                    .font(.body)
                    .fixedSize(horizontal: false, vertical: true)
            }
            HStack(spacing: 8) {
                if prop.isIllustrativeLine {
                    Text("Illustrative line").font(.caption).foregroundColor(.readableSecondary)
                }
                Text(prop.label.capitalized).font(.caption)
                    .foregroundColor(prop.isExperimental ? .readableAttention : .readableSecondary)
            }
        }
        .padding(.vertical, 4)
    }
}
