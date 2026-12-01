import Foundation

/// Signed envelope (ADR-0002). The payload is carried as base64 of the exact bytes the server
/// signed; the app verifies those bytes BEFORE decoding them, so nothing is re-serialised.
struct SnapshotEnvelope: Codable {
    let alg: String?
    let keyId: String?
    let payloadB64: String
    let sigB64: String?
    let unsigned: Bool?

    enum CodingKeys: String, CodingKey {
        case alg
        case keyId = "key_id"
        case payloadB64 = "payload_b64"
        case sigB64 = "sig_b64"
        case unsigned
    }
}

/// Snapshot payload, schema 2.x (ios/backend/snapshot_server.py; golden fixture in tests/fixtures).
struct SnapshotPayload: Codable {
    let schemaVersion: String
    let generatedUtc: String
    let dataAsOf: DataAsOf
    let auditAsOf: String?
    let dataGapNote: String?      // e.g. "week 12 is not included yet" (schema 2.1)
    let engine: EngineInfo
    let attribution: String
    let honesty: String
    let props: [Prop]

    enum CodingKeys: String, CodingKey {
        case schemaVersion = "schema_version"
        case generatedUtc = "generated_utc"
        case dataAsOf = "data_as_of"
        case auditAsOf = "audit_as_of"
        case dataGapNote = "data_gap_note"
        case engine, attribution, honesty, props
    }

    /// Major version of the schema ("2.0" -> 2). The app refuses majors it does not know.
    var schemaMajor: Int? { Int(schemaVersion.split(separator: ".").first ?? "") }
}

struct DataAsOf: Codable, Equatable {
    let season: Int
    let week: Int
    var display: String { "Data through \(season) week \(week)" }
}

struct EngineInfo: Codable {
    let name: String
    let nMonteCarlo: Int
    let interval: Double
    let seed: Int

    enum CodingKeys: String, CodingKey {
        case name
        case nMonteCarlo = "n_monte_carlo"
        case interval, seed
    }
}
