import Foundation
import SwiftUI

/// Dark-mode colours with measured contrast against both the page (#000000) and grouped-list
/// (#1C1C1E) backgrounds. System `.secondary` and `.orange` can fall below the audit threshold
/// after SwiftUI applies opacity to small text.
extension Color {
    static let readableSecondary = Color(red: 0.78, green: 0.78, blue: 0.81)
    static let readableAttention = Color(red: 1.00, green: 0.73, blue: 0.29)
}

/// Human-readable dates with spaces, e.g. "Dec 1, 2026, 01:57 UTC" or "Nov 27, 2026".
/// Raw ISO tokens cannot wrap and truncate at the largest text sizes (Dynamic Type audit, I4).
enum Readable {
    static func date(_ raw: String) -> String {
        let iso = ISO8601DateFormatter()
        let out = DateFormatter()
        out.locale = Locale(identifier: "en_US_POSIX")
        out.timeZone = TimeZone(identifier: "UTC")
        if let d = iso.date(from: raw) {
            out.dateFormat = "MMM d, yyyy, HH:mm 'UTC'"
            return out.string(from: d)
        }
        let day = DateFormatter()
        day.locale = Locale(identifier: "en_US_POSIX")
        day.dateFormat = "yyyy-MM-dd"
        if let d = day.date(from: raw) {
            out.dateFormat = "MMM d, yyyy"
            return out.string(from: d)
        }
        return raw
    }
}
