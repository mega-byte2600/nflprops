import CryptoKit
import Foundation

/// Verifies and loads signed snapshots (ADR-0002). The app holds only PUBLIC keys.
enum SnapshotClient {
    enum Failure: Error, Equatable {
        case unsigned
        case unsupportedAlgorithm
        case unknownKeyId
        case badSignature
        case malformed
        case unsupportedSchemaMajor(Int?)
    }

    /// Schema majors this build understands. A newer major means "update the app".
    static let supportedMajors: Set<Int> = [2]

    /// Production public keys, key_id -> raw 32-byte key (base64). Empty until the owner
    /// creates the production key (backlog O3): Release builds then trust nothing and fail
    /// closed, which is the safe default.
    static let productionKeys: [String: String] = [:]

    /// Verify the signature over the exact payload bytes, THEN decode. Never re-serialises.
    static func verify(_ env: SnapshotEnvelope, trusted: [String: String]) throws -> SnapshotPayload {
        if env.unsigned == true { throw Failure.unsigned }
        guard let sigB64 = env.sigB64, let sig = Data(base64Encoded: sigB64) else {
            throw Failure.unsigned
        }
        guard env.alg == "Ed25519" else { throw Failure.unsupportedAlgorithm }
        guard let keyId = env.keyId, let keyB64 = trusted[keyId],
              let keyRaw = Data(base64Encoded: keyB64) else { throw Failure.unknownKeyId }
        guard let body = Data(base64Encoded: env.payloadB64),
              let key = try? Curve25519.Signing.PublicKey(rawRepresentation: keyRaw) else {
            throw Failure.malformed
        }
        guard key.isValidSignature(sig, for: body) else { throw Failure.badSignature }
        return try decodeChecked(body)
    }

    /// Development only: decode an explicitly unsigned envelope. Callers gate it to DEBUG.
    static func decodeUnsignedForDevelopment(_ env: SnapshotEnvelope) throws -> SnapshotPayload {
        guard env.unsigned == true, let body = Data(base64Encoded: env.payloadB64) else {
            throw Failure.malformed
        }
        return try decodeChecked(body)
    }

    static func decodeChecked(_ body: Data) throws -> SnapshotPayload {
        guard let payload = try? JSONDecoder().decode(SnapshotPayload.self, from: body) else {
            throw Failure.malformed
        }
        guard let major = payload.schemaMajor, supportedMajors.contains(major) else {
            throw Failure.unsupportedSchemaMajor(payload.schemaMajor)
        }
        return payload
    }

    static func loadEnvelope(from url: URL) throws -> SnapshotEnvelope {
        try JSONDecoder().decode(SnapshotEnvelope.self, from: Data(contentsOf: url))
    }

    static var bundledURL: URL? {
        Bundle.main.url(forResource: "props_snapshot", withExtension: "json")
    }
}
