import SwiftUI

/// 20-dot quantile dotplot (Kay et al., CHI 2016; Fernandes et al., CHI 2018; ADR-0008).
/// Each dot is one of 20 equally likely outcomes. Dots over the line are FILLED, dots at or
/// under it are HOLLOW, so the meaning never depends on colour alone (WCAG 2.2 SC 1.4.1).
struct QuantileDotplot: View {
    let quantiles: [Double]
    let line: Double
    var columns: Int = 10

    private struct Dot: Identifiable {
        let id: Int
        let column: Int
        let row: Int
        let over: Bool
    }

    private var lo: Double { min(quantiles.min() ?? line, line) }
    private var hi: Double { max(quantiles.max() ?? line, line) }

    private var dots: [Dot] {
        let span = max(hi - lo, 1e-9)
        var heights = Array(repeating: 0, count: columns)
        return quantiles.sorted().enumerated().map { i, q in
            let c = min(columns - 1, max(0, Int(((q - lo) / span) * Double(columns))))
            defer { heights[c] += 1 }
            return Dot(id: i, column: c, row: heights[c], over: q > line)
        }
    }

    private var maxStack: Int {
        Dictionary(grouping: dots, by: \.column).values.map(\.count).max() ?? 1
    }

    var body: some View {
        GeometryReader { geo in
            let w = geo.size.width
            let colW = w / CGFloat(columns)
            let d = min(colW * 0.8, 18)
            let base = geo.size.height - d / 2
            let span = max(hi - lo, 1e-9)
            let lineX = CGFloat((line - lo) / span) * w
            ZStack(alignment: .topLeading) {
                ForEach(dots) { dot in
                    let x = colW * (CGFloat(dot.column) + 0.5)
                    let y = base - CGFloat(dot.row) * d * 1.15
                    Group {
                        if dot.over {
                            Circle().fill(Color.accentColor)
                        } else {
                            Circle().stroke(Color.readableSecondary, lineWidth: 2)
                        }
                    }
                    .frame(width: d, height: d)
                    .position(x: x, y: y)
                }
                Rectangle()
                    .fill(Color.primary)
                    .frame(width: 2, height: geo.size.height)
                    .position(x: min(max(lineX, 1), w - 1), y: geo.size.height / 2)
            }
        }
        .frame(height: CGFloat(maxStack) * 21 + 12)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(accessibilitySummary)
    }

    var accessibilitySummary: String {
        let over = quantiles.filter { $0 > line }.count
        let sorted = quantiles.sorted()
        let mid = sorted.isEmpty ? 0 : (sorted[9] + sorted[10]) / 2
        return "Twenty likely outcomes: \(over) are over the line of \(String(format: "%.1f", line)). "
            + "The middle outcome is \(String(format: "%.0f", mid))."
    }
}
