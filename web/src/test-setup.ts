import "@testing-library/jest-dom/vitest"
import { cleanup } from "@testing-library/react"
import { afterEach, beforeEach, vi } from "vitest"
import { FakeSource } from "./test-fakes"

beforeEach(() => {
  FakeSource.made = []
  vi.stubGlobal("EventSource", FakeSource)
})

afterEach(cleanup)
