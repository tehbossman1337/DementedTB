// dt-ai: reads one order email (JSON on stdin) and returns what Apple Intelligence found in it (JSON on stdout).
// Runs entirely on this Mac with Apple's on-device Foundation Models (macOS 26 or newer, Apple Intelligence turned on).
// Built without the macOS 26 SDK it still compiles, and simply answers {"available": false}.
import Foundation
#if canImport(FoundationModels)
import FoundationModels
#endif

struct Input: Decodable { let sender: String; let subject: String; let body: String }

func emit(_ obj: [String: Any]) {
    let data = (try? JSONSerialization.data(withJSONObject: obj, options: [])) ?? Data("{}".utf8)
    FileHandle.standardOutput.write(data)
    FileHandle.standardOutput.write(Data("\n".utf8))
}

#if canImport(FoundationModels)
@available(macOS 26.0, *)
@Generable
struct OrderGuess {
    @Guide(description: "true only if this email is about a purchase order (confirmation, shipping, delivery, cancellation or refund)")
    var isOrder: Bool
    @Guide(description: "The store's name, e.g. Target, Walmart, Pokémon Center. Empty if unknown.")
    var retailer: String
    @Guide(description: "The order number exactly as written in the email. Empty if there is none.")
    var orderNumber: String
    @Guide(description: "One of: placed, shipped, delayed, out_for_delivery, delivered, cancelled, refunded")
    var status: String
    @Guide(description: "The main product name. Empty if not mentioned.")
    var product: String
    @Guide(description: "Quantity of the main product, 1 if not stated")
    var quantity: Int
    @Guide(description: "Order total in dollars as a plain number like 54.99, or empty if not stated")
    var total: String
    @Guide(description: "Carrier tracking number if present, else empty")
    var tracking: String
}
#endif

@main
struct Main {
    static func main() async {
        let args = CommandLine.arguments
        #if canImport(FoundationModels)
        if #available(macOS 26.0, *) {
            let model = SystemLanguageModel.default
            switch model.availability {
            case .available:
                break
            case .unavailable(let why):
                emit(["available": false, "reason": String(describing: why)]); return
            @unknown default:
                emit(["available": false, "reason": "unknown"]); return
            }
            if args.contains("--check") { emit(["available": true]); return }
            let raw = FileHandle.standardInput.readDataToEndOfFile()
            guard let inp = try? JSONDecoder().decode(Input.self, from: raw) else { emit(["available": true, "error": "bad input"]); return }
            let body = String(inp.body.prefix(6000))
            let session = LanguageModelSession(instructions: """
                You read shopping emails and pull out order details. Only use facts written in the email. \
                Never invent an order number, price or tracking number: leave the field empty instead.
                """)
            do {
                let r = try await session.respond(to: "From: \(inp.sender)\nSubject: \(inp.subject)\n\n\(body)", generating: OrderGuess.self)
                let g = r.content
                emit(["available": true, "is_order": g.isOrder, "retailer": g.retailer, "order_number": g.orderNumber, "status": g.status,
                      "product": g.product, "qty": g.quantity, "total": g.total, "tracking": g.tracking])
            } catch {
                emit(["available": true, "error": String(describing: error)])
            }
            return
        }
        #endif
        emit(["available": false, "reason": "Needs macOS 26 with Apple Intelligence"])
    }
}
