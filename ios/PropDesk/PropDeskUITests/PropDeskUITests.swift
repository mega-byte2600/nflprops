import XCTest

/// I6 (ADR-0008): screenshots of each screen at the default text size and at the largest
/// accessibility size, kept as CI artifacts for `/ios-ux review`, plus Apple's built-in
/// accessibility audit. The app currently forces dark mode, so only dark is captured.
final class PropDeskUITests: XCTestCase {
    override func setUp() { continueAfterFailure = true }

    private func launch(contentSize: String?) -> XCUIApplication {
        let app = XCUIApplication()
        if let size = contentSize {
            app.launchArguments += ["-UIPreferredContentSizeCategoryName", size]
        }
        app.launch()
        return app
    }

    private func snap(_ app: XCUIApplication, _ name: String) {
        let shot = XCTAttachment(screenshot: app.screenshot())
        shot.name = name
        shot.lifetime = .keepAlways
        add(shot)
    }

    private func tour(_ app: XCUIApplication, label: String) {
        XCTAssertTrue(app.navigationBars["This Week"].waitForExistence(timeout: 10))
        snap(app, "01-this-week-\(label)")
        let firstRow = app.cells.firstMatch
        XCTAssertTrue(firstRow.waitForExistence(timeout: 5), "no prop rows rendered")
        firstRow.tap()
        snap(app, "02-detail-\(label)")
        app.tabBars.buttons["Search"].tap()            // switching tabs needs no back tap
        XCTAssertTrue(app.navigationBars["Search"].waitForExistence(timeout: 5))
        snap(app, "03-search-\(label)")
        app.tabBars.buttons["Method"].tap()
        XCTAssertTrue(app.navigationBars["Method"].waitForExistence(timeout: 5))
        snap(app, "04-method-\(label)")
    }

    func testScreenshotsDefaultSize() {
        tour(launch(contentSize: nil), label: "default")
    }

    func testScreenshotsLargestAccessibilitySize() {
        tour(launch(contentSize: "UICTContentSizeCategoryAccessibilityXXXL"), label: "AX5")
    }

    /// Runs Apple's audit. Real accessibility issues are reported as test failures by the
    /// audit itself and are never retried. Only the infrastructure error "Audit failed to
    /// complete in time" (code -56, seen on a loaded CI simulator) gets one retry.
    @available(iOS 17.0, *)
    private func audit(_ app: XCUIApplication) throws {
        // Every issue is printed with its element so fixes are targeted, and still FAILS the
        // test (the handler returns false = not ignored). Nothing is waived.
        let report: (XCUIAccessibilityAuditIssue) throws -> Bool = { issue in
            print("AUDIT-ISSUE \(issue.compactDescription) | element: "
                  + "\(issue.element?.label ?? "-") | \(issue.element?.elementType.rawValue ?? 0)"
                  + " | \(issue.detailedDescription.replacingOccurrences(of: "\n", with: " "))")
            return false
        }
        do {
            try app.performAccessibilityAudit(for: .all, report)
        } catch let error as NSError
            where error.domain == "com.apple.xcode.xctest.accessibilityAudit" && error.code == -56 {
            try app.performAccessibilityAudit(for: .all, report)
        }
    }

    /// Audit a screen only once it has finished appearing. Auditing mid-transition measured
    /// the previous screen's text against the incoming one (I4 run 4: detail flagged LIST rows).
    private func settle(_ app: XCUIApplication, until element: XCUIElement) {
        XCTAssertTrue(element.waitForExistence(timeout: 10), "screen did not appear")
        let still = expectation(description: "transition finished")
        DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) { still.fulfill() }
        wait(for: [still], timeout: 5)
    }

    func testAccessibilityAuditListScreen() throws {
        guard #available(iOS 17.0, *) else { throw XCTSkip("performAccessibilityAudit needs iOS 17") }
        let app = launch(contentSize: nil)
        settle(app, until: app.cells.firstMatch)
        try audit(app)
    }

    func testAccessibilityAuditMethodScreen() throws {
        guard #available(iOS 17.0, *) else { throw XCTSkip("performAccessibilityAudit needs iOS 17") }
        let app = launch(contentSize: nil)
        XCTAssertTrue(app.tabBars.buttons["Method"].waitForExistence(timeout: 10))
        app.tabBars.buttons["Method"].tap()
        settle(app, until: app.staticTexts["Data through"])
        try audit(app)
    }

    func testAccessibilityAuditDetailScreen() throws {
        guard #available(iOS 17.0, *) else { throw XCTSkip("performAccessibilityAudit needs iOS 17") }
        let app = launch(contentSize: nil)
        let firstProp = app.descendants(matching: .any)
            .matching(NSPredicate(format: "identifier BEGINSWITH 'prop-row-'"))
            .firstMatch
        XCTAssertTrue(firstProp.waitForExistence(timeout: 10))
        firstProp.tap()
        settle(app, until: app.scrollViews["prop-detail-screen"])
        try audit(app)
    }
}
