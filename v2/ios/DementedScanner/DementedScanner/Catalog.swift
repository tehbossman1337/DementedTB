import Foundation

/// The offline Pokémon set catalog (bundled as catalog.json). Used to name an unknown barcode quickly, offline —
/// pick a set + a product type and the Mac remembers that barcode forever.
struct Catalog {
    struct PkSet: Identifiable, Decodable { let id: String; let name: String; let series: String; let released: String }
    let sets: [PkSet]
    let productTypes: [String]

    static let shared: Catalog = load()

    private static func load() -> Catalog {
        guard let url = Bundle.main.url(forResource: "catalog", withExtension: "json"),
              let data = try? Data(contentsOf: url),
              let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
            return Catalog(sets: [], productTypes: ["Elite Trainer Box", "Booster Box", "Booster Bundle", "Booster Pack", "Tin"])
        }
        let setsData = (try? JSONSerialization.data(withJSONObject: obj["sets"] ?? [])) ?? Data()
        let sets = (try? JSONDecoder().decode([PkSet].self, from: setsData)) ?? []
        let types = (obj["product_types"] as? [String]) ?? []
        return Catalog(sets: sets, productTypes: types)
    }

    func sets(matching q: String) -> [PkSet] {
        let t = q.trimmingCharacters(in: .whitespaces).lowercased()
        if t.isEmpty { return sets }
        return sets.filter { $0.name.lowercased().contains(t) || $0.series.lowercased().contains(t) }
    }
}
