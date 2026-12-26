import XCTest
@testable import RBKitchen

final class KitchenTests: XCTestCase {
    func testKitchenSearchResultsUseOpaqueSelections() throws {
        let payload = Data(#"[{"id":"r1","kind":"Recipe","title":"Crab cakes","detail":"Lemon"}]"#.utf8)
        let results = try JSONDecoder().decode([KitchenHit].self, from: payload)
        let hit = try XCTUnwrap(results.first)
        XCTAssertEqual(hit.id, "r1")
        XCTAssertEqual(hit.kind, "Recipe")
        XCTAssertEqual(hit.title, "Crab cakes")
        XCTAssertEqual(hit.detail, "Lemon")
        XCTAssertThrowsError(try JSONDecoder().decode(KitchenHit.self, from: Data(#"{"url":"/chat"}"#.utf8)))
    }

    @MainActor
    func testNativeDraftIgnoresLateEchoesAndResetsOnNavigation() async {
        let bridge = AgentBridge()
        var next = AgentState()
        next.workspace = true
        next.thread = "a"
        bridge.accept(next)
        bridge.edit("lemon")
        bridge.edit("lemon and dill")
        next.text = "lemon"
        next.revision = 1
        bridge.accept(next)
        XCTAssertEqual(bridge.text, "lemon and dill")
        next.revision = 2
        next.text = ""
        next.busy = true
        bridge.accept(next)
        bridge.edit("late edit")
        XCTAssertEqual(bridge.text, "")
        next.busy = false
        next.thread = "b"
        next.text = "new draft"
        bridge.accept(next)
        XCTAssertEqual(bridge.text, "new draft")
        bridge.focused = true
        bridge.reset()
        XCTAssertFalse(bridge.focused)
        XCTAssertFalse(bridge.active)
        XCTAssertTrue(bridge.text.isEmpty)
        XCTAssertTrue(bridge.history.isEmpty)
        XCTAssertTrue(bridge.state.thread.isEmpty)
    }

    @MainActor
    func testMalformedBridgeCannotReplaceWebControls() async {
        let bridge = AgentBridge()
        bridge.receive(["kind": "state", "page": UUID().uuidString, "state": ["text": "incomplete"]])
        XCTAssertFalse(bridge.active)
        XCTAssertTrue(bridge.text.isEmpty)
    }

    func testDeviceChecklistTracksOnlyChangesAndCanReplay() throws {
        let item = GrocerySnapshot.Row(id: "a", name: "3 limes", version: "revision", checked: false)
        let snapshot = GrocerySnapshot(scope: "test", period: "14", items: [item], editable: true)
        var copy = DeviceChecklist(snapshot: snapshot)
        XCTAssertEqual(copy.remaining, 1)
        XCTAssertFalse(copy.complete)
        XCTAssertNil(copy.payload)
        copy.toggle(item)
        XCTAssertEqual(copy.remaining, 0)
        XCTAssertTrue(copy.complete)
        let saved = try JSONEncoder().encode(copy)
        var restored = try JSONDecoder().decode(DeviceChecklist.self, from: saved)
        XCTAssertTrue(restored.isChecked(item))
        let request = try XCTUnwrap(restored.payload)
        XCTAssertEqual(request["scope"] as? String, "test")
        let edits = try XCTUnwrap(request["changes"] as? [[String: Any]])
        XCTAssertEqual(edits.first?["version"] as? String, "revision")
        XCTAssertNil(edits.first?["name"])
        restored.toggle(item)
        XCTAssertFalse(restored.complete)
        XCTAssertNil(restored.payload)
    }

    func testEmptyChecklistIsNotACompletedShop() {
        let empty = GrocerySnapshot(scope: "test", period: "14", items: [], editable: true)
        XCTAssertFalse(DeviceChecklist(snapshot: empty).complete)
    }

    func testReopenRestoresOnlySafeKitchenRoutes() throws {
        let root = try XCTUnwrap(Site.base)
        func route(_ path: String) -> String { Site.returnPath(for: URL(string: path, relativeTo: root)?.absoluteURL) }
        XCTAssertEqual(route("/chat?id=tea&new=1"), "/chat?id=tea")
        XCTAssertEqual(route("/plan/cook?date=2026-12-22&key=late%20dinner"), "/plan/cook?date=2026-12-22&key=late%20dinner")
        XCTAssertEqual(route("/library/cook/tea-001?anything=else"), "/library/cook/tea-001")
        XCTAssertEqual(route("/plan/grocery?unused=1"), "/plan/grocery")
        XCTAssertEqual(route("/reset-password#token=unused"), "/")
        XCTAssertEqual(route("/api/kitchen/shop"), "/")
        XCTAssertEqual(route("/library/cook/a%2Fb"), "/")
        XCTAssertEqual(route("https://other.example/chat?id=history"), "/")
        XCTAssertEqual(Site.returnPath(for: nil), "/")
    }

    func testNativeVersionTokenComesFromTheInstalledBundle() {
        XCTAssertEqual(Site.nativeToken, "ArbyNative/\(Site.version).\(Site.build)")
        XCTAssertNotEqual(Site.version, "0.0.0")
        XCTAssertNotEqual(Site.build, "0")
    }

    func testSelectedShoppingPeriodSupersedesPreviousSave() {
        XCTAssertEqual(ShoppingPeriod.choose("6", saved: "14"), .week)
        XCTAssertEqual(ShoppingPeriod.choose("", saved: "custom"), .personal)
        XCTAssertEqual(ShoppingPeriod.choose(nil, saved: "0"), .today)
        XCTAssertEqual(ShoppingPeriod.choose("invalid", saved: nil), .fortnight)
        XCTAssertEqual(Set(ShoppingPeriod.allCases.map(\.rawValue)), ["0","2","6","14","all","custom"])
    }

    func testViewOnlyKitchenDoesNotQueueCheckmarks() {
        let item = GrocerySnapshot.Row(id: "a", name: "Bread", version: "1", checked: false)
        var copy = DeviceChecklist(snapshot: GrocerySnapshot(scope: "s", period: "0", items: [item], editable: false))
        copy.toggle(item)
        XCTAssertNil(copy.payload)
    }

    func testSharedContentIsReviewedAsTextOrWebAddress() {
        XCTAssertTrue(Capture(kind: .link, text: "https://example.org/soup").valid)
        XCTAssertFalse(Capture(kind: .link, text: "file:///soup.txt").valid)
        XCTAssertFalse(Capture(kind: .text, text: "\n ").valid)
        XCTAssertFalse(Capture(kind: .receipt, text: String(repeating: "x", count: 20001)).valid)
    }

    func testGrocerySuggestionsPreserveFoodsAndSkipPaymentLines() {
        let raw = "5 limes $3.00\nWhole milk 2.49\nSubtotal 5.49\nVISA 1010\nThank you"
        XCTAssertEqual(Receipt.suggested(raw), "5 limes\nWhole milk")
    }

    func testTimerUsesRemainingTimeAfterPermissionAndRejectsStaleRequests() {
        let now = Date(timeIntervalSince1970: 200)
        XCTAssertEqual(TimerAlerts.delay(until: 220000, now: now), 20)
        XCTAssertEqual(TimerAlerts.delay(until: 220000, now: now.addingTimeInterval(7)), 13)
        XCTAssertNil(TimerAlerts.delay(until: 199999, now: now))
        XCTAssertNil(TimerAlerts.delay(until: Int64.max, now: now))
    }

    func testNativeFeaturesAreLimitedToConfiguredHost() throws {
        let site = try XCTUnwrap(Site.base)
        XCTAssertTrue(Site.accepts(site.appendingPathComponent("calendar")))
        XCTAssertFalse(Site.accepts(URL(string: "http://" + Site.host)))
        XCTAssertFalse(Site.accepts(URL(string: "https://other.example")))
    }
}
