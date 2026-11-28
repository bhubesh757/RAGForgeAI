import { beforeEach, describe, expect, it } from "vitest";

import { nextNodeId, useFlowEditorStore } from "@/stores/flowEditorStore";
import { nodeDefinitions } from "@/test/fixtures";

const [inputDef, outputDef] = nodeDefinitions;
const store = () => useFlowEditorStore.getState();

describe("flow editor store", () => {
  beforeEach(() => store().load({ schema_version: 1, nodes: [], edges: [], viewport: {} }));

  it("adds nodes with unique ids, selects them and marks dirty", () => {
    const a = store().addNode(inputDef, { x: 0, y: 0 }, { name: "q" });
    const b = store().addNode(inputDef, { x: 10, y: 0 }, {});
    expect([a, b]).toEqual(["input_1", "input_2"]);
    expect(store().selectedNodeId).toBe("input_2");
    expect(store().dirty).toBe(true);
    expect(nextNodeId("core.input", store().nodes)).toBe("input_3");
  });

  it("connects, removes a node with its edges, and supports undo/redo", () => {
    const a = store().addNode(inputDef, { x: 0, y: 0 }, {});
    const b = store().addNode(outputDef, { x: 0, y: 0 }, {});
    store().connect(a, "text", b, "value");
    expect(store().edges).toHaveLength(1);
    store().removeNode(a);
    expect(store().nodes.map((n) => n.id)).toEqual([b]);
    expect(store().edges).toHaveLength(0);
    store().undo();
    expect(store().nodes).toHaveLength(2);
    expect(store().edges).toHaveLength(1);
    store().redo();
    expect(store().nodes).toHaveLength(1);
  });

  it("coalesces consecutive edits of the same field into one undo step", () => {
    const a = store().addNode(inputDef, { x: 0, y: 0 }, { name: "" });
    store().updateConfig(a, "name", "q");
    store().updateConfig(a, "name", "qu");
    store().updateConfig(a, "name", "que");
    store().undo();
    expect(store().nodes[0].data.config.name).toBe("");
    store().updateConfig(a, "default_value", undefined);
    expect("default_value" in store().nodes[0].data.config).toBe(false);
  });

  it("removes nodes and their edges through React Flow changes", () => {
    const a = store().addNode(inputDef, { x: 0, y: 0 }, {});
    const b = store().addNode(outputDef, { x: 0, y: 0 }, {});
    store().connect(a, "text", b, "value");
    store().onNodesChange([{ type: "remove", id: a }]);
    expect(store().edges).toHaveLength(0);
    expect(store().past.length).toBeGreaterThan(0);
  });

  it("load resets history and dirty state; markSaved clears dirty", () => {
    store().addNode(inputDef, { x: 0, y: 0 }, {});
    store().markSaved();
    expect(store().dirty).toBe(false);
    store().load({ schema_version: 1, nodes: [], edges: [], viewport: {} });
    expect(store().past).toEqual([]);
    expect(store().nodes).toEqual([]);
  });
});
