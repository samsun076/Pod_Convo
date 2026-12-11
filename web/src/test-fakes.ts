/** Stands in for the browser's EventSource (the network edge). jsdom has none. */
export class FakeSource extends EventTarget {
  static made: FakeSource[] = []
  readyState = 1
  url: string
  constructor(url: string) {
    super()
    this.url = url
    FakeSource.made.push(this)
  }
  close() {
    this.readyState = 2
  }
  /** Push one server event to every open stream. */
  static emit(type: string, data: unknown) {
    for (const source of FakeSource.made.filter((s) => s.readyState !== 2)) {
      source.dispatchEvent(new MessageEvent(type, { data: JSON.stringify(data) }))
    }
  }
}
