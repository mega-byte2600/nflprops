import CryptoKit
import XCTest
@testable import PropDesk

/// I3 (ADR-0002): the app verifies Ed25519 over the exact payload bytes, rejects tampering,
/// unknown keys, unsigned data in Release, and schema majors it does not know. The signed
/// fixture is the SAME file the Python suite verifies (tests/fixtures/snapshot_golden_signed.json).
final class SnapshotDecodingTests: XCTestCase {
    /// PUBLIC test-vector key: seed = SHA-256("propdesk-public-test-vector-v1"). Never trusted
    /// by the app itself; tests pass it explicitly.
    private static let testSeed = Data(SHA256.hash(data: Data("propdesk-public-test-vector-v1".utf8)))
    private static let testKey = try! Curve25519.Signing.PrivateKey(rawRepresentation: testSeed)
    private static let testKeyId = "aa5aed8c4b80d448"
    private static var trusted: [String: String] {
        [testKeyId: testKey.publicKey.rawRepresentation.base64EncodedString()]
    }

    private func fixture(_ name: String) throws -> SnapshotEnvelope {
        let url = try XCTUnwrap(Bundle(for: Self.self).url(forResource: name, withExtension: "json"),
                                "\(name).json missing from the test bundle")
        return try SnapshotClient.loadEnvelope(from: url)
    }

    func testTestVectorKeyMatchesPython() {
        XCTAssertEqual(Self.testKey.publicKey.rawRepresentation.base64EncodedString(),
                       "r5gMqP0dcuqpGS3LzWJJgYsVSB6n8BafmZvNfVH+Odk=")
    }

    func testSignedGoldenFixtureVerifiesAndDecodes() throws {
        let p = try SnapshotClient.verify(try fixture("snapshot_golden_signed"), trusted: Self.trusted)
        XCTAssertEqual(p.schemaVersion, "2.0")
        XCTAssertEqual(p.props.count, 3)
        for prop in p.props {
            XCTAssertEqual(prop.quantiles20.count, 20)
            XCTAssertLessThanOrEqual(prop.q10, prop.median)
            XCTAssertLessThanOrEqual(prop.median, prop.q90)
            XCTAssertNil(prop.edge)
            XCTAssertTrue(prop.isIllustrativeLine)
        }
    }

    func testOneBitTamperIsRejected() throws {
        let env = try fixture("snapshot_golden_signed")
        var body = try XCTUnwrap(Data(base64Encoded: env.payloadB64))
        body[body.count - 3] ^= 0x01
        let bad = SnapshotEnvelope(alg: env.alg, keyId: env.keyId,
                                   payloadB64: body.base64EncodedString(),
                                   sigB64: env.sigB64, unsigned: nil)
        XCTAssertThrowsError(try SnapshotClient.verify(bad, trusted: Self.trusted)) {
            XCTAssertEqual($0 as? SnapshotClient.Failure, .badSignature)
        }
    }

    func testUnknownKeyAndUnsignedAreRejected() throws {
        let env = try fixture("snapshot_golden_signed")
        XCTAssertThrowsError(try SnapshotClient.verify(env, trusted: [:])) {
            XCTAssertEqual($0 as? SnapshotClient.Failure, .unknownKeyId)
        }
        let unsigned = SnapshotEnvelope(alg: nil, keyId: nil, payloadB64: env.payloadB64,
                                        sigB64: nil, unsigned: true)
        XCTAssertThrowsError(try SnapshotClient.verify(unsigned, trusted: Self.trusted)) {
            XCTAssertEqual($0 as? SnapshotClient.Failure, .unsigned)
        }
    }

    func testUnknownSchemaMajorIsRejectedEvenWhenSigned() throws {
        let body = try XCTUnwrap(Data(base64Encoded: try fixture("snapshot_golden_signed").payloadB64))
        var json = try XCTUnwrap(JSONSerialization.jsonObject(with: body) as? [String: Any])
        json["schema_version"] = "3.0"
        let newBody = try JSONSerialization.data(withJSONObject: json)
        let env = SnapshotEnvelope(alg: "Ed25519", keyId: Self.testKeyId,
                                   payloadB64: newBody.base64EncodedString(),
                                   sigB64: try Self.testKey.signature(for: newBody).base64EncodedString(),
                                   unsigned: nil)
        XCTAssertThrowsError(try SnapshotClient.verify(env, trusted: Self.trusted)) {
            XCTAssertEqual($0 as? SnapshotClient.Failure, .unsupportedSchemaMajor(3))
        }
    }

    func testReleaseBuildRefusesUnsignedBundledSnapshot() {
        let url = Bundle(for: Self.self).url(forResource: "props_snapshot", withExtension: "json")
        let store = SnapshotStore(trustedKeys: [:], allowUnsignedPreview: false, bundledURL: url)
        XCTAssertTrue(store.props.isEmpty)
        XCTAssertNotNil(store.loadError)
    }

    func testDebugBuildShowsLabelledUnsignedPreview() {
        let url = Bundle(for: Self.self).url(forResource: "props_snapshot", withExtension: "json")
        let store = SnapshotStore(trustedKeys: [:], allowUnsignedPreview: true, bundledURL: url)
        XCTAssertNil(store.loadError, store.loadError ?? "")
        XCTAssertEqual(store.trust, .unsignedPreview)
        XCTAssertFalse(store.props.isEmpty)
    }

    func testVerifiedFixtureLoadsThroughTheStore() {
        let url = Bundle(for: Self.self).url(forResource: "snapshot_golden_signed", withExtension: "json")
        let store = SnapshotStore(trustedKeys: Self.trusted, allowUnsignedPreview: false, bundledURL: url)
        XCTAssertEqual(store.trust, .verified(keyId: Self.testKeyId))
        XCTAssertEqual(store.props.count, 3)
    }

    // MARK: I4 (ADR-0008)

    private func prop(_ q: [Double], line: Double, p: Double?) -> Prop {
        Prop(player: "A", team: "KC", opponent: "LV", gameday: "2026-12-06", stat: "rushing_yards",
             line: line, lineSource: "illustrative:x", lineAsOf: "2026-12-01", pOver: p, mean: 50,
             median: 50, q10: q.first ?? 0, q90: q.last ?? 0, quantiles20: q, edge: nil,
             label: "decision-grade", labelReason: nil)
    }

    func testDotplotSpeaksTheSameCountItDraws() {
        let q = (0..<20).map { Double($0) * 10 }          // 0...190
        let pr = prop(q, line: 95.5, p: 0.5)
        XCTAssertEqual(pr.dotsOver, 10)
        let plot = QuantileDotplot(quantiles: q, line: 95.5)
        XCTAssertTrue(plot.accessibilitySummary.hasPrefix("Twenty likely outcomes: 10 are over the line of 95.5."),
                      plot.accessibilitySummary)
    }

    func testNoProbabilityMeansNoNaturalFrequency() {
        let pr = prop(Array(repeating: 1, count: 20), line: 0.5, p: nil)
        XCTAssertNil(pr.overInTwenty)
        XCTAssertEqual(pr.pOverPercent, "Not shown")
    }

    func testSlateIsGroupedByGameNotRankedByProbability() {
        let url = Bundle(for: Self.self).url(forResource: "props_snapshot", withExtension: "json")
        let store = SnapshotStore(trustedKeys: [:], allowUnsignedPreview: true, bundledURL: url)
        let games = store.games
        XCTAssertGreaterThan(games.count, 1)
        XCTAssertEqual(games.map(\.key), games.map(\.key).sorted())   // day, then matchup
        for g in games {
            XCTAssertEqual(g.props.map(\.player), g.props.map(\.player).sorted())
        }
    }
}
