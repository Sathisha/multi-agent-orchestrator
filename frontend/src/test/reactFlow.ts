/**
 * jsdom has no layout, so React Flow would never measure a node and would leave out
 * its edges. Gives every element a size and stubs the browser APIs it calls.
 * Call it once at the top of a test file that renders the real canvas.
 */
export function mockReactFlowLayout() {
    globalThis.ResizeObserver = class {
        constructor(private callback: ResizeObserverCallback) {}
        observe(target: Element) {
            this.callback([{ target } as ResizeObserverEntry], this)
        }
        unobserve() {}
        disconnect() {}
    }
    globalThis.DOMMatrixReadOnly = class {
        m22 = 1
    } as unknown as typeof DOMMatrixReadOnly
    Object.defineProperties(HTMLElement.prototype, {
        offsetWidth: { configurable: true, get: () => 180 },
        offsetHeight: { configurable: true, get: () => 60 },
    })
    // Edge labels measure their text
    ;(SVGElement.prototype as unknown as { getBBox: () => object }).getBBox = () => ({ x: 0, y: 0, width: 0, height: 0 })
}
