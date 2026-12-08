import SwiftUI
import UIKit

@main
struct PropDeskApp: App {
    @StateObject private var store = SnapshotStore()

    init() {
        // The default unselected tab-item grey fails WCAG contrast on the dark bar (I4 audit).
        let bar = UITabBarAppearance()
        bar.configureWithOpaqueBackground()
        bar.backgroundColor = .black
        let item = UITabBarItemAppearance()
        let readable = UIColor(white: 0.82, alpha: 1)
        item.normal.iconColor = readable
        item.normal.titleTextAttributes = [.foregroundColor: readable]
        item.selected.iconColor = .white
        item.selected.titleTextAttributes = [.foregroundColor: UIColor.white]
        bar.stackedLayoutAppearance = item
        bar.inlineLayoutAppearance = item
        bar.compactInlineLayoutAppearance = item
        UITabBar.appearance().standardAppearance = bar
        UITabBar.appearance().scrollEdgeAppearance = bar
    }

    var body: some Scene {
        WindowGroup {
            ContentView()
                .environmentObject(store)
                .preferredColorScheme(.dark)
        }
    }
}

/// Where the shown data came from. Always visible to the user (ADR-0008: status first).
enum SnapshotTrust: Equatable {
    case verified(keyId: String)
    case unsignedPreview          // DEBUG builds only, always labelled
    case unavailable
}

/// Loads the newest snapshot the app can trust: a verified cached download, else the bundled
/// snapshot. Release builds never show unverified data (ADR-0002, fail closed).
final class SnapshotStore: ObservableObject {
    @Published private(set) var props: [Prop] = []
    @Published private(set) var payload: SnapshotPayload?
    @Published private(set) var trust: SnapshotTrust = .unavailable
    @Published private(set) var loadError: String?

    private let trustedKeys: [String: String]
    private let allowUnsignedPreview: Bool

    init(trustedKeys: [String: String] = SnapshotClient.productionKeys,
         allowUnsignedPreview: Bool = SnapshotStore.isDebugBuild,
         bundledURL: URL? = SnapshotClient.bundledURL) {
        self.trustedKeys = trustedKeys
        self.allowUnsignedPreview = allowUnsignedPreview
        if let cached = Self.cacheURL, FileManager.default.fileExists(atPath: cached.path),
           load(from: cached) {
            return
        }
        guard let url = bundledURL else {
            loadError = "No snapshot is bundled with this build."
            return
        }
        _ = load(from: url)
    }

    static var isDebugBuild: Bool {
        #if DEBUG
        return true
        #else
        return false
        #endif
    }

    /// Verify, then publish. Returns false (and leaves a user-facing reason) on failure.
    @discardableResult
    func load(from url: URL) -> Bool {
        do {
            let env = try SnapshotClient.loadEnvelope(from: url)
            do {
                let p = try SnapshotClient.verify(env, trusted: trustedKeys)
                publish(p, trust: .verified(keyId: env.keyId ?? ""))
                return true
            } catch SnapshotClient.Failure.unsigned where allowUnsignedPreview {
                publish(try SnapshotClient.decodeUnsignedForDevelopment(env), trust: .unsignedPreview)
                return true
            }
        } catch SnapshotClient.Failure.unsupportedSchemaMajor {
            loadError = "This data needs a newer version of Prop Desk. Please update the app."
        } catch {
            loadError = "The data could not be verified, so nothing is shown. (\(error))"
        }
        return false
    }

    /// Download a newer signed snapshot; it replaces the shown data only if it verifies.
    func refresh(from url: URL) async {
        guard let (data, response) = try? await URLSession.shared.data(from: url),
              (response as? HTTPURLResponse)?.statusCode == 200,
              let env = try? JSONDecoder().decode(SnapshotEnvelope.self, from: data),
              let p = try? SnapshotClient.verify(env, trusted: trustedKeys) else { return }
        if let cache = Self.cacheURL {
            try? FileManager.default.createDirectory(at: cache.deletingLastPathComponent(),
                                                     withIntermediateDirectories: true)
            try? data.write(to: cache, options: .atomic)
        }
        await MainActor.run { publish(p, trust: .verified(keyId: env.keyId ?? "")) }
    }

    private func publish(_ p: SnapshotPayload, trust: SnapshotTrust) {
        payload = p
        props = p.props
        self.trust = trust
        loadError = nil
    }

    static var cacheURL: URL? {
        FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first?
            .appendingPathComponent("last_verified_snapshot.json")
    }

    /// Grouped by player, then stat: never sorted by probability (ADR-0005/0008).
    var propsSorted: [Prop] {
        props.sorted { ($0.player, $0.stat) < ($1.player, $1.stat) }
    }

    struct Game {
        let key: String
        let title: String
        let props: [Prop]
    }

    /// The slate grouped by game (day, then matchup), players alphabetical inside a game.
    var games: [Game] {
        let groups = Dictionary(grouping: props) { p -> String in
            let pair = [p.team ?? "", p.opponent ?? ""].sorted().joined(separator: "|")
            return "\(p.gameday ?? "")#\(pair)"
        }
        return groups.keys.sorted().map { key in
            let ps = groups[key]!.sorted { ($0.player, $0.stat) < ($1.player, $1.stat) }
            let first = ps[0]
            let teams = [first.team, first.opponent].compactMap { $0 }.sorted()
            let title = teams.count == 2 ? "\(teams[0]) vs \(teams[1]) · \(first.dayLabel)" : "Props"
            return Game(key: key, title: title, props: ps)
        }
    }
}

/// Three peer tabs, each with its own navigation stack (Apple HIG; ADR-0008).
struct ContentView: View {
    @EnvironmentObject var store: SnapshotStore

    var body: some View {
        TabView {
            NavigationStack { ThisWeekView() }
                .tabItem { Label("This Week", systemImage: "calendar") }
            NavigationStack { SearchView() }
                .tabItem { Label("Search", systemImage: "magnifyingglass") }
            NavigationStack { MethodView() }
                .tabItem { Label("Method", systemImage: "info.circle") }
        }
        // iOS 26's floating tab bar otherwise composites over scrolling text and causes both
        // a real readability problem and Apple's contrast audit to fail.
        .toolbarBackground(.black, for: .tabBar)
        .toolbarBackground(.visible, for: .tabBar)
    }
}
