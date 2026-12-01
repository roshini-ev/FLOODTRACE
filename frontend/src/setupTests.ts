import "@testing-library/jest-dom";
import { vi } from "vitest";

// Mock maplibre-gl in jsdom test environment where WebGL is unavailable
vi.mock("maplibre-gl", () => {
  class MockMap {
    addControl() {}
    remove() {}
    isStyleLoaded() {
      return true;
    }
    once() {}
    getLayer() {
      return null;
    }
    removeLayer() {}
    getSource() {
      return null;
    }
    removeSource() {}
    addSource() {}
    addLayer() {}
  }
  class MockMarker {
    setLngLat() {
      return this;
    }
    addTo() {
      return this;
    }
    remove() {}
  }
  class MockNavigationControl {}
  return {
    default: {
      Map: MockMap,
      Marker: MockMarker,
      NavigationControl: MockNavigationControl,
    },
  };
});
