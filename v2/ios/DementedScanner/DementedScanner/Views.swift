import SwiftUI

// MARK: - Root
struct RootView: View {
    @ObservedObject var client = ToolboxClient.shared
    var body: some View {
        if client.paired {
            TabView {
                ScanView().tabItem { Label("Scan", systemImage: "barcode.viewfinder") }
                InventoryView().tabItem { Label("Inventory", systemImage: "shippingbox") }
                SettingsView().tabItem { Label("Settings", systemImage: "gearshape") }
            }
        } else {
            PairView()
        }
    }
}

// MARK: - Pair
struct PairView: View {
    @ObservedObject var client = ToolboxClient.shared
    @State private var host = ToolboxClient.shared.host
    @State private var code = ""
    @State private var error = ""
    @State private var busy = false

    var body: some View {
        NavigationStack {
            Form {
                Section("Your Mac") {
                    TextField("mac-mini.local:8765", text: $host)
                        .autocorrectionDisabled().textInputAutocapitalization(.never).keyboardType(.URL)
                }
                Section("Pairing code") {
                    TextField("6 digits shown in Toolbox → Settings", text: $code)
                        .keyboardType(.numberPad)
                }
                if !error.isEmpty { Text(error).foregroundStyle(.red).font(.footnote) }
                Button(busy ? "Pairing…" : "Pair") { pair() }
                    .disabled(busy || host.isEmpty || code.count < 6)
            }
            .navigationTitle("Connect to Toolbox")
        }
    }

    private func pair() {
        busy = true; error = ""
        Task {
            do { try await client.pair(host: host, code: code) }
            catch { self.error = error.localizedDescription }
            busy = false
        }
    }
}

// MARK: - Scan
struct ScanView: View {
    @ObservedObject var client = ToolboxClient.shared
    @State private var banner = "Point the camera at a barcode"
    @State private var bannerGood = true
    @State private var unknownUPC: String?
    @State private var suggestedName = ""
    @State private var busy = false

    var body: some View {
        NavigationStack {
            ZStack(alignment: .bottom) {
                BarcodeScanner { code in handle(code) }
                    .ignoresSafeArea()
                Text(banner)
                    .font(.headline).foregroundStyle(.white)
                    .padding().frame(maxWidth: .infinity)
                    .background((bannerGood ? Color.green : Color.red).opacity(0.85))
            }
            .navigationTitle("Scan").navigationBarTitleDisplayMode(.inline)
            .sheet(item: Binding(get: { unknownUPC.map { IdentifiedString($0) } },
                                 set: { unknownUPC = $0?.value })) { wrapped in
                NameItemView(upc: wrapped.value, suggested: suggestedName) { named in
                    banner = named ? "Added to stock" : "Point the camera at a barcode"; bannerGood = true
                }
            }
        }
    }

    private func handle(_ code: String) {
        guard !busy else { return }
        busy = true; banner = "Looking up \(code)…"; bannerGood = true
        Task {
            do {
                let r = try await client.scan(upc: code)
                if r.matched, let it = r.item {
                    banner = "\(it.name) → \(it.qty) in stock"; bannerGood = true
                } else {
                    suggestedName = r.suggestedName
                    unknownUPC = r.upc
                    banner = r.suggestedName.isEmpty ? "New barcode — name it" : "Found: \(r.suggestedName)"; bannerGood = true
                }
            } catch { banner = error.localizedDescription; bannerGood = false }
            busy = false
        }
    }
}

struct IdentifiedString: Identifiable { let value: String; var id: String { value }; init(_ v: String) { value = v } }

// MARK: - Name an unknown barcode
struct NameItemView: View {
    let upc: String
    var suggested: String = ""
    var done: (Bool) -> Void
    @Environment(\.dismiss) private var dismiss
    @State private var name = ""
    @State private var setName = ""
    @State private var type = "Elite Trainer Box"
    @State private var qty = 1
    @State private var cost = ""
    @State private var setQuery = ""
    @State private var error = ""
    @State private var busy = false
    private let catalog = Catalog.shared

    var body: some View {
        NavigationStack {
            Form {
                Section("Barcode") { Text(upc).font(.system(.body, design: .monospaced)) }
                Section("Product") {
                    TextField("Name", text: $name)
                    Picker("Type", selection: $type) {
                        ForEach(catalog.productTypes, id: \.self) { Text($0) }
                    }
                }
                Section("Set (optional)") {
                    TextField("Filter sets…", text: $setQuery).autocorrectionDisabled()
                    Picker("Set", selection: $setName) {
                        Text("—").tag("")
                        ForEach(catalog.sets(matching: setQuery)) { s in
                            Text("\(s.name)  ·  \(s.released.prefix(4))").tag(s.name)
                        }
                    }
                }
                Section {
                    Stepper("Quantity: \(qty)", value: $qty, in: 1...999)
                    TextField("Cost each (optional)", text: $cost).keyboardType(.decimalPad)
                }
                if !error.isEmpty { Text(error).foregroundStyle(.red).font(.footnote) }
            }
            .navigationTitle("New item")
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Cancel") { done(false); dismiss() } }
                ToolbarItem(placement: .confirmationAction) {
                    Button(busy ? "Saving…" : "Save") { save() }.disabled(busy || name.isEmpty)
                }
            }
            .onAppear { if name.isEmpty { name = suggested } }
        }
    }

    private func save() {
        busy = true; error = ""
        let finalName = name.isEmpty && !setName.isEmpty ? "\(setName) \(type)" : name
        Task {
            do {
                _ = try await ToolboxClient.shared.name(upc: upc, name: finalName, setName: setName, type: type,
                                                        qty: qty, cost: Double(cost))
                done(true); dismiss()
            } catch { self.error = error.localizedDescription; busy = false }
        }
    }
}

// MARK: - Inventory
struct InventoryView: View {
    @State private var items: [ToolboxClient.Item] = []
    @State private var units = 0
    @State private var retail = 0.0
    @State private var query = ""
    @State private var error = ""

    var body: some View {
        NavigationStack {
            List {
                Section { Text("\(units) units · $" + String(format: "%.2f", retail) + " retail").foregroundStyle(.secondary) }
                ForEach(items) { it in
                    HStack {
                        VStack(alignment: .leading) {
                            Text(it.name)
                            if let s = it.set_name, !s.isEmpty { Text(s).font(.caption).foregroundStyle(.secondary) }
                        }
                        Spacer()
                        Text("×\(it.qty)").monospacedDigit().foregroundStyle(.secondary)
                    }
                }
                if !error.isEmpty { Text(error).foregroundStyle(.red) }
            }
            .searchable(text: $query)
            .onChange(of: query) { _ in Task { await reload() } }
            .refreshable { await reload() }
            .task { await reload() }
            .navigationTitle("Inventory")
        }
    }

    private func reload() async {
        do { let r = try await ToolboxClient.shared.inventory(query: query); items = r.items; units = r.units; retail = r.retail; error = "" }
        catch { self.error = error.localizedDescription }
    }
}

// MARK: - Settings
struct SettingsView: View {
    @ObservedObject var client = ToolboxClient.shared
    @State private var host = ToolboxClient.shared.host
    var body: some View {
        NavigationStack {
            Form {
                Section("Mac address") {
                    TextField("mac-mini.local:8765", text: $host)
                        .autocorrectionDisabled().textInputAutocapitalization(.never)
                    Button("Save address") { client.setHost(host) }
                }
                Section {
                    Button("Unpair this phone", role: .destructive) { client.unpair() }
                } footer: {
                    Text("Away from home? Put this phone and the Mac on Tailscale, then use the Tailscale address here.")
                }
            }
            .navigationTitle("Settings")
        }
    }
}
