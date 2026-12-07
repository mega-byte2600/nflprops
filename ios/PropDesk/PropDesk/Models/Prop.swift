import Foundation

/// One priced prop from the snapshot (schema 2.x). Mirrors snapshot_server.py field-for-field.
struct Prop: Codable, Identifiable, Hashable {
    let player: String
    let team: String?           // schema 2.1 (additive)
    let opponent: String?
    let gameday: String?        // "YYYY-MM-DD"
    let stat: String
    let line: Double
    let lineSource: String
    let lineAsOf: String
    let pOver: Double?          // null when the stat is not decision-grade (ADR-0003)
    let mean: Double
    let median: Double
    let q10: Double
    let q90: Double
    let quantiles20: [Double]   // 20-dot quantile dotplot (ADR-0008)
    let edge: Double?           // null without a real market price (ADR-0004)
    let label: String           // decision-grade | modest edge | experimental
    let labelReason: String?

    var id: String { "\(player)-\(stat)-\(line)-\(gameday ?? "")" }

    /// Number of the 20 quantile dots above the line (what the dotplot shows).
    var dotsOver: Int { quantiles20.filter { $0 > line }.count }

    var matchup: String {
        guard let t = team, let o = opponent else { return "Other" }
        return "\(t) vs \(o)"
    }

    /// "Thu, Dec 3" from "2026-12-03" (falls back to the raw string).
    var dayLabel: String {
        guard let g = gameday else { return "" }
        let inFmt = DateFormatter()
        inFmt.locale = Locale(identifier: "en_US_POSIX")
        inFmt.dateFormat = "yyyy-MM-dd"
        guard let d = inFmt.date(from: g) else { return g }
        let out = DateFormatter()
        out.setLocalizedDateFormatFromTemplate("EEE MMM d")
        return out.string(from: d)
    }

    enum CodingKeys: String, CodingKey {
        case player, team, opponent, gameday, stat, line
        case lineSource = "line_source"
        case lineAsOf = "line_as_of"
        case pOver = "p_over"
        case mean, median, q10, q90, quantiles20, edge, label
        case labelReason = "label_reason"
    }

    var isIllustrativeLine: Bool { lineSource.hasPrefix("illustrative") }
    var isExperimental: Bool { label == "experimental" }

    /// Natural frequency first (ADR-0008): "about 12 in 20 games".
    var overInTwenty: Int? { pOver.map { Int(($0 * 20).rounded()) } }

    var pOverPercent: String {
        guard let p = pOver else { return "Not shown" }
        return String(format: "%.0f%%", p * 100)
    }

    /// Human label for the stat, e.g. "rec yds".
    var statLabel: String {
        switch stat {
        case "receiving_yards": return "rec yds"
        case "rushing_yards": return "rush yds"
        case "passing_yards": return "pass yds"
        case "receptions": return "receptions"
        case "passing_tds": return "pass TD"
        case "rushing_tds": return "rush TD"
        case "receiving_tds": return "rec TD"
        default: return stat
        }
    }
}
