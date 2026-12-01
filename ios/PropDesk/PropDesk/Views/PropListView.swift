import SwiftUI

/// Home: props grouped by player (never ranked by probability), with data status on top.
struct PropListView: View {
    @EnvironmentObject var store: SnapshotStore

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            if let err = store.loadError {
                Text(err)
                    .font(.footnote).foregroundColor(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
                    .padding()
            } else {
                StatusLine()
                List(store.propsSorted) { prop in
                    NavigationLink(destination: PropDetailView(prop: prop)) {
                        PropRow(prop: prop)
                    }
                }
                .listStyle(.plain)
            }
        }
        .toolbar {
            ToolbarItem(placement: .navigationBarTrailing) {
                NavigationLink(destination: SettingsView()) {
                    Image(systemName: "gearshape")
                }
                .accessibilityLabel("Settings and method")
            }
        }
    }
}

/// Freshness and provenance, always visible (ADR-0008).
struct StatusLine: View {
    @EnvironmentObject var store: SnapshotStore

    var body: some View {
        HStack(spacing: 6) {
            if let p = store.payload {
                Text(p.dataAsOf.display)
            }
            if store.trust == .unsignedPreview {
                Text("· Unsigned preview").foregroundColor(.orange)
            }
        }
        .font(.footnote)
        .foregroundColor(.secondary)
        .padding(.horizontal)
        .padding(.vertical, 6)
        .accessibilityElement(children: .combine)
    }
}

struct PropRow: View {
    let prop: Prop

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack(alignment: .firstTextBaseline) {
                Text(prop.player).font(.headline)
                Spacer()
                Text("Over \(String(format: "%.1f", prop.line)) \(prop.statLabel)")
                    .font(.subheadline).foregroundColor(.secondary)
            }
            if let n = prop.overInTwenty {
                Text("About \(n) in 20 games go over (\(prop.pOverPercent))")
                    .font(.title3).bold()
                    .fixedSize(horizontal: false, vertical: true)
            }
            Text("Typical range \(String(format: "%.0f", prop.q10))–\(String(format: "%.0f", prop.q90)) · median \(String(format: "%.0f", prop.median))")
                .font(.subheadline).foregroundColor(.secondary)
            HStack(spacing: 8) {
                if prop.isIllustrativeLine {
                    Text("Illustrative line").font(.caption).foregroundColor(.secondary)
                }
                if prop.isExperimental {
                    Text("Experimental").font(.caption).foregroundColor(.orange)
                }
            }
        }
        .padding(.vertical, 4)
    }
}
