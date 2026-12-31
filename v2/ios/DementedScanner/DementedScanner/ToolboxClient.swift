import Foundation
import Security

/// Talks to Demented Toolbox running on the Mac mini. Pairs once with a 6-digit code to get a token, stores it in the
/// Keychain, and sends it as a Bearer header on every request. Nothing here reaches the internet except your Mac.
@MainActor
final class ToolboxClient: ObservableObject {
    static let shared = ToolboxClient()

    @Published var host: String = UserDefaults.standard.string(forKey: "dt_host") ?? ""
    @Published var paired: Bool = false

    private var token: String? { didSet { paired = (token?.isEmpty == false) } }

    private init() {
        token = Keychain.read("dt_token")
        paired = (token?.isEmpty == false)
    }

    // Build a base URL from a host the user typed: "mac-mini.local:8765", "192.168.1.20:8765", or a full http URL.
    private func baseURL() -> URL? {
        var h = host.trimmingCharacters(in: .whitespaces)
        if h.isEmpty { return nil }
        if !h.hasPrefix("http://") && !h.hasPrefix("https://") { h = "http://" + h }
        guard var comps = URLComponents(string: h) else { return nil }
        if comps.port == nil { comps.port = 8765 }   // default to the Toolbox port if none was typed
        comps.path = ""
        return comps.url
    }

    struct APIError: LocalizedError { let message: String; var errorDescription: String? { message } }

    private func request(_ path: String, body: [String: Any]? = nil) async throws -> [String: Any] {
        guard let base = baseURL(), let url = URL(string: path, relativeTo: base) else {
            throw APIError(message: "Set your Mac's address in Settings first.")
        }
        var req = URLRequest(url: url, timeoutInterval: 15)
        if let body { req.httpMethod = "POST"; req.httpBody = try JSONSerialization.data(withJSONObject: body)
            req.setValue("application/json", forHTTPHeaderField: "Content-Type") }
        if let token { req.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization") }
        let (data, resp) = try await URLSession.shared.data(for: req)
        let json = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] ?? [:]
        if let http = resp as? HTTPURLResponse, !(200...299).contains(http.statusCode) {
            throw APIError(message: (json["error"] as? String) ?? "Couldn't reach Toolbox (\(http.statusCode)).")
        }
        return json
    }

    // MARK: pairing
    func pair(host: String, code: String) async throws {
        self.host = host
        UserDefaults.standard.set(host, forKey: "dt_host")
        let r = try await request("/api/phone/claim", body: ["code": code])
        guard let t = r["token"] as? String, !t.isEmpty else { throw APIError(message: "Pairing failed.") }
        Keychain.write("dt_token", t); token = t
    }

    func unpair() { Keychain.delete("dt_token"); token = nil }

    func setHost(_ h: String) { host = h; UserDefaults.standard.set(h, forKey: "dt_host") }

    // MARK: inventory
    struct Item: Identifiable, Decodable {
        let id: Int; let name: String; let qty: Int
        let set_name: String?; let product_type: String?; let cost: Double?; let price: Double?; let upc: String?
    }

    struct ScanResult { let matched: Bool; let upc: String; let item: Item?; let isNew: Bool; let suggestedName: String }

    func scan(upc: String, qty: Int = 1) async throws -> ScanResult {
        let r = try await request("/api/inventory/scan", body: ["upc": upc, "qty": qty])
        let matched = (r["matched"] as? Bool) ?? false
        let item = decodeItem(r["item"])
        let suggestion = (r["suggestion"] as? [String: Any])?["name"] as? String ?? ""
        return ScanResult(matched: matched, upc: (r["upc"] as? String) ?? upc, item: item,
                          isNew: (r["new"] as? Bool) ?? false, suggestedName: suggestion)
    }

    func name(upc: String, name: String, setName: String, type: String, qty: Int, cost: Double?) async throws -> Item? {
        var body: [String: Any] = ["upc": upc, "name": name, "set_name": setName, "product_type": type, "qty": qty]
        if let cost { body["cost"] = cost }
        let r = try await request("/api/inventory/name", body: body)
        return decodeItem(r["item"])
    }

    func inventory(query: String = "") async throws -> (items: [Item], units: Int, retail: Double) {
        let r = try await request("/api/inventory?q=\(query.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) ?? "")")
        let items = decodeItems(r["items"])
        let sum = r["summary"] as? [String: Any]
        return (items, (sum?["units"] as? Int) ?? 0, (sum?["retail_value"] as? Double) ?? 0)
    }

    func adjust(id: Int, delta: Int) async throws { _ = try await request("/api/inventory/adjust", body: ["id": id, "delta": delta]) }

    private func decodeItem(_ any: Any?) -> Item? {
        guard let any, let data = try? JSONSerialization.data(withJSONObject: any) else { return nil }
        return try? JSONDecoder().decode(Item.self, from: data)
    }
    private func decodeItems(_ any: Any?) -> [Item] {
        guard let any, let data = try? JSONSerialization.data(withJSONObject: any) else { return [] }
        return (try? JSONDecoder().decode([Item].self, from: data)) ?? []
    }
}

/// Minimal Keychain string storage for the pairing token.
enum Keychain {
    static func write(_ key: String, _ value: String) {
        let q: [String: Any] = [kSecClass as String: kSecClassGenericPassword, kSecAttrAccount as String: key]
        SecItemDelete(q as CFDictionary)
        var add = q; add[kSecValueData as String] = Data(value.utf8)
        SecItemAdd(add as CFDictionary, nil)
    }
    static func read(_ key: String) -> String? {
        var q: [String: Any] = [kSecClass as String: kSecClassGenericPassword, kSecAttrAccount as String: key,
                                kSecReturnData as String: true, kSecMatchLimit as String: kSecMatchLimitOne]
        var out: AnyObject?
        guard SecItemCopyMatching(q as CFDictionary, &out) == errSecSuccess, let d = out as? Data else { return nil }
        return String(data: d, encoding: .utf8)
    }
    static func delete(_ key: String) {
        SecItemDelete([kSecClass as String: kSecClassGenericPassword, kSecAttrAccount as String: key] as CFDictionary)
    }
}
