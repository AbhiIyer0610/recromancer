// A fake AudioContext for tests. It records what was created and scheduled and makes no sound.

export class FakeParam {
  value = 0;
  readonly values: number[] = [];

  setValueAtTime(value: number): this {
    this.value = value;
    this.values.push(value);
    return this;
  }

  linearRampToValueAtTime(value: number): this {
    this.values.push(value);
    return this;
  }

  exponentialRampToValueAtTime(value: number): this {
    this.values.push(value);
    return this;
  }
}

export class FakeNode {
  readonly connected: unknown[] = [];
  disconnectCount = 0;

  connect(target: unknown): unknown {
    this.connected.push(target);
    return target;
  }

  disconnect(): void {
    this.disconnectCount += 1;
  }
}

export class FakeSource extends FakeNode {
  type = "sine";
  readonly frequency = new FakeParam();
  buffer: unknown = null;
  readonly started: number[] = [];
  readonly stopped: number[] = [];
  onended: (() => void) | null = null;

  start(when = 0): void {
    this.started.push(when);
  }

  stop(when = 0): void {
    this.stopped.push(when);
  }
}

export class FakeGain extends FakeNode {
  readonly gain = new FakeParam();
}

export class FakeFilter extends FakeNode {
  type = "lowpass";
  readonly frequency = new FakeParam();
  readonly Q = new FakeParam();
}

export class FakeAudioContext {
  static instances: FakeAudioContext[] = [];

  static reset(): void {
    FakeAudioContext.instances = [];
  }

  currentTime = 0;
  sampleRate = 8000;
  state: "suspended" | "running" | "closed" = "suspended";
  readonly destination = new FakeNode();
  readonly oscillators: FakeSource[] = [];
  readonly bufferSources: FakeSource[] = [];
  readonly gains: FakeGain[] = [];
  readonly filters: FakeFilter[] = [];
  resumeCalls = 0;
  closeCalls = 0;
  /** Set to make every createOscillator call throw, to test that errors are swallowed. */
  failOscillators = false;

  constructor() {
    FakeAudioContext.instances.push(this);
  }

  createOscillator(): FakeSource {
    if (this.failOscillators) {
      throw new Error("oscillator failed");
    }
    const node = new FakeSource();
    this.oscillators.push(node);
    return node;
  }

  createBufferSource(): FakeSource {
    const node = new FakeSource();
    this.bufferSources.push(node);
    return node;
  }

  createGain(): FakeGain {
    const node = new FakeGain();
    this.gains.push(node);
    return node;
  }

  createBiquadFilter(): FakeFilter {
    const node = new FakeFilter();
    this.filters.push(node);
    return node;
  }

  createBuffer(...[, length]: [number, number, number]) {
    const data = new Float32Array(length);
    return { length, getChannelData: () => data };
  }

  resume(): Promise<void> {
    this.resumeCalls += 1;
    this.state = "running";
    return Promise.resolve();
  }

  close(): Promise<void> {
    this.closeCalls += 1;
    this.state = "closed";
    return Promise.resolve();
  }

  /** Every started source, oscillators first. */
  get sources(): FakeSource[] {
    return [...this.oscillators, ...this.bufferSources];
  }
}

/** The fake, typed as the real constructor so it can be passed to createSoundController. */
export const FakeAudioContextClass = FakeAudioContext as unknown as new () => AudioContext;
