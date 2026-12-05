import SwiftUI

/// Tab 2. "Where's my player?" Recognition over recall (Nielsen #6).
struct SearchView: View {
    @EnvironmentObject var store: SnapshotStore
    @State private var query = ""

    private var players: [String] {
        let all = Array(Set(store.props.map(\.player))).sorted()
        let q = query.trimmingCharacters(in: .whitespaces)
        return q.isEmpty ? all : all.filter { $0.localizedCaseInsensitiveContains(q) }
    }

    var body: some View {
        List(players, id: \.self) { name in
            NavigationLink(value: PlayerRef(name: name)) { Text(name) }
        }
        .safeAreaInset(edge: .bottom) { Color.clear.frame(height: 72) }
        .searchable(text: $query, prompt: "Player name")
        .navigationTitle("Search")
        .navigationDestination(for: PlayerRef.self) { PlayerPropsView(name: $0.name) }
        .navigationDestination(for: Prop.self) { PropDetailView(prop: $0) }
    }
}

struct PlayerRef: Hashable { let name: String }

struct PlayerPropsView: View {
    let name: String
    @EnvironmentObject var store: SnapshotStore

    var body: some View {
        List(store.props.filter { $0.player == name }) { prop in
            NavigationLink(value: prop) { PropRow(prop: prop) }
                .accessibilityIdentifier("prop-row-\(prop.id)")
        }
        .navigationTitle(name)
    }
}
