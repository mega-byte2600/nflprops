import Foundation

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
