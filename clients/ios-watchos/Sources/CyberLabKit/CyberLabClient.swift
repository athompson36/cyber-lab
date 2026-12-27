import Foundation

/// Typed async/await Swift client for Cyber-Lab's versioned `/api/v1` API (iOS 17+ / watchOS 10+).
public struct CyberLabHealth: Codable, Sendable {
    public let status: String
    public let apiVersion: String
    public let authRequiredForMutations: Bool

    enum CodingKeys: String, CodingKey {
        case status
        case apiVersion = "api_version"
        case authRequiredForMutations = "auth_required_for_mutations"
    }
}

public struct CyberLabSummary: Codable, Sendable {
    public let apiVersion: String
    public let deviceCount: Int
    public let connectedPorts: [String]
    public let benchDetections: [String]
    public let activeProcedureStep: String
    public let eduPendingReviews: Int

    enum CodingKeys: String, CodingKey {
        case apiVersion = "api_version"
        case deviceCount = "device_count"
        case connectedPorts = "connected_ports"
        case benchDetections = "bench_detections"
        case activeProcedureStep = "active_procedure_step"
        case eduPendingReviews = "edu_pending_reviews"
    }
}

public struct CyberLabChatResponse: Codable, Sendable {
    public let apiVersion: String
    public let mode: String
    public let intent: String
    public let reply: String
    public let spokenReply: String
    public let wakeWordMatched: Bool

    enum CodingKeys: String, CodingKey {
        case apiVersion = "api_version"
        case mode, intent, reply
        case spokenReply = "spoken_reply"
        case wakeWordMatched = "wake_word_matched"
    }
}

public actor CyberLabClient {
    private let baseURL: URL
    private let apiToken: String?
    private let session: URLSession

    public init(baseURL: URL = URL(string: "http://192.168.4.100:5050/api/v1")!, apiToken: String? = nil, session: URLSession = .shared) {
        self.baseURL = baseURL
        self.apiToken = apiToken
        self.session = session
    }

    private func makeRequest(path: String, method: String = "GET", body: Data? = nil) -> URLRequest {
        var req = URLRequest(url: baseURL.appendingPathComponent(path))
        req.httpMethod = method
        req.setValue("application/json", forHTTPHeaderField: "Accept")
        if let token = apiToken, !token.isEmpty {
            req.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
        }
        if let body {
            req.httpBody = body
            req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        }
        return req
    }

    public func health() async throws -> CyberLabHealth {
        let (data, _) = try await session.data(for: makeRequest(path: "health"))
        return try JSONDecoder().decode(CyberLabHealth.self, from: data)
    }

    public func summary() async throws -> CyberLabSummary {
        let (data, _) = try await session.data(for: makeRequest(path: "summary"))
        return try JSONDecoder().decode(CyberLabSummary.self, from: data)
    }

    public func sendChat(_ message: String, mode: String = "hybrid", source: String = "watchos") async throws -> CyberLabChatResponse {
        let payload = try JSONSerialization.data(withJSONObject: [
            "message": message,
            "mode": mode,
            "source": source,
        ])
        let (data, _) = try await session.data(for: makeRequest(path: "chat", method: "POST", body: payload))
        return try JSONDecoder().decode(CyberLabChatResponse.self, from: data)
    }
}
