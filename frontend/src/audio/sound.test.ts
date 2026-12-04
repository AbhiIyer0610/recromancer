import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { FakeAudioContext, FakeAudioContextClass } from "../test/fakeAudio";
import { MASTER_GAIN, PEAK_GAIN, type SoundName, createSoundController } from "./sound";

const SOUNDS: SoundName[] = ["creak", "whoosh", "chime", "thump"];

function controller(overrides: Parameters<typeof createSoundController>[0] = {}) {
  return createSoundController({
    audioContext: FakeAudioContextClass,
    reducedMotion: () => false,
    random: () => 0.5,
    ...overrides,
  });
}

function context(): FakeAudioContext {
  const created = FakeAudioContext.instances[0];
  if (created === undefined) {
    throw new Error("no AudioContext was created");
  }
  return created;
}

beforeEach(() => {
  FakeAudioContext.reset();
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("creation", () => {
  it("creates no AudioContext at import or at construction", () => {
    const sound = controller();
    expect(FakeAudioContext.instances).toHaveLength(0);
    expect(sound.isOn()).toBe(false);
    expect(sound.supported).toBe(true);
  });

  it("creates exactly one AudioContext, on turnOn, and resumes it", () => {
    const sound = controller();
    expect(sound.turnOn()).toBe(true);
    expect(FakeAudioContext.instances).toHaveLength(1);
    expect(context().resumeCalls).toBe(1);
    expect(sound.isOn()).toBe(true);
    expect(sound.turnOn()).toBe(true);
    expect(FakeAudioContext.instances).toHaveLength(1);
  });

  it("routes everything through one low master gain into the destination", () => {
    const sound = controller();
    sound.turnOn();
    const master = context().gains[0];
    expect(master?.gain.value).toBe(MASTER_GAIN);
    expect(MASTER_GAIN).toBeLessThanOrEqual(0.5);
    expect(master?.connected).toContain(context().destination);
  });
});

describe("no AudioContext", () => {
  it("is a safe no-op", () => {
    const sound = createSoundController({ audioContext: null, reducedMotion: () => false });
    const listener = vi.fn();
    sound.subscribe(listener);
    expect(sound.supported).toBe(false);
    expect(sound.turnOn()).toBe(false);
    expect(sound.isOn()).toBe(false);
    for (const name of SOUNDS) {
      expect(() => {
        sound.play(name);
      }).not.toThrow();
    }
    expect(() => {
      sound.stopAll();
      sound.turnOff();
      sound.dispose();
    }).not.toThrow();
    expect(listener).not.toHaveBeenCalled();
    expect(FakeAudioContext.instances).toHaveLength(0);
  });

  it("is a safe no-op with the real jsdom globals (no AudioContext there)", () => {
    const sound = createSoundController({ reducedMotion: () => false });
    expect(sound.supported).toBe(false);
    expect(sound.turnOn()).toBe(false);
    expect(() => {
      sound.play("creak");
    }).not.toThrow();
  });

  it("picks up a global AudioContext looked up lazily, and the webkit fallback", () => {
    const sound = createSoundController({ reducedMotion: () => false });
    expect(sound.supported).toBe(false);
    vi.stubGlobal("webkitAudioContext", FakeAudioContextClass);
    expect(sound.supported).toBe(true);
    expect(sound.turnOn()).toBe(true);
    expect(FakeAudioContext.instances).toHaveLength(1);
  });

  it("returns false from turnOn when the constructor throws", () => {
    const Broken = class {
      constructor() {
        throw new Error("blocked");
      }
    } as unknown as new () => AudioContext;
    const sound = createSoundController({ audioContext: Broken, reducedMotion: () => false });
    expect(sound.turnOn()).toBe(false);
    expect(sound.isOn()).toBe(false);
  });
});

describe("reduced motion", () => {
  it("refuses to turn on and creates no AudioContext", () => {
    const sound = controller({ reducedMotion: () => true });
    expect(sound.turnOn()).toBe(false);
    expect(sound.isOn()).toBe(false);
    sound.play("chime");
    expect(FakeAudioContext.instances).toHaveLength(0);
  });

  it("plays nothing, and reports off, when reduced motion is switched on later", () => {
    let reduced = false;
    const sound = controller({ reducedMotion: () => reduced });
    sound.turnOn();
    sound.play("thump");
    expect(context().oscillators).toHaveLength(1);
    reduced = true;
    expect(sound.isOn()).toBe(false);
    sound.play("thump");
    sound.play("chime");
    expect(context().oscillators).toHaveLength(1);
    reduced = false;
    expect(sound.isOn()).toBe(true);
  });
});

describe("the four sounds", () => {
  it("plays nothing while sound is off", () => {
    const sound = controller();
    for (const name of SOUNDS) {
      sound.play(name);
    }
    expect(FakeAudioContext.instances).toHaveLength(0);
    sound.turnOn();
    sound.turnOff();
    sound.play("creak");
    expect(context().sources).toHaveLength(0);
  });

  it("creak: one sawtooth through a band-pass filter for about a second", () => {
    const sound = controller();
    sound.turnOn();
    sound.play("creak");
    const ctx = context();
    expect(ctx.oscillators).toHaveLength(1);
    expect(ctx.oscillators[0]?.type).toBe("sawtooth");
    expect(ctx.oscillators[0]?.started).toEqual([0]);
    expect(ctx.oscillators[0]?.stopped).toEqual([1]);
    expect(ctx.filters).toHaveLength(1);
    expect(ctx.filters[0]?.type).toBe("bandpass");
    expect(ctx.filters[0]?.frequency.values.length).toBeGreaterThan(1);
  });

  it("whoosh: filtered noise from a generated buffer, not from a file", () => {
    const random = vi.fn(() => 0.25);
    const sound = controller({ random });
    sound.turnOn();
    sound.play("whoosh");
    const ctx = context();
    expect(ctx.bufferSources).toHaveLength(1);
    expect(ctx.bufferSources[0]?.buffer).not.toBeNull();
    expect(ctx.bufferSources[0]?.started).toEqual([0]);
    expect(ctx.filters[0]?.type).toBe("bandpass");
    expect(random.mock.calls.length).toBeGreaterThan(1000);
    expect(ctx.oscillators).toHaveLength(0);
  });

  it("chime: two sines, a fifth-ish apart", () => {
    const sound = controller();
    sound.turnOn();
    sound.play("chime");
    const oscillators = context().oscillators;
    expect(oscillators).toHaveLength(2);
    expect(oscillators.map((osc) => osc.type)).toEqual(["sine", "sine"]);
    expect(oscillators.map((osc) => osc.frequency.value)).toEqual([880, 1318.5]);
  });

  it("thump: one low sine that falls in pitch", () => {
    const sound = controller();
    sound.turnOn();
    sound.play("thump");
    const osc = context().oscillators[0];
    expect(osc?.type).toBe("sine");
    expect(osc?.frequency.values).toEqual([110, 45]);
  });

  it.each(SOUNDS)("%s stays at or under its peak gain, all of it low", (name) => {
    const sound = controller();
    sound.turnOn();
    const ctx = context();
    const master = ctx.gains[0];
    sound.play(name);
    const voiceGains = ctx.gains.filter((gain) => gain !== master);
    expect(voiceGains.length).toBeGreaterThan(0);
    const peak = Math.max(...voiceGains.flatMap((gain) => gain.gain.values));
    expect(peak).toBeLessThanOrEqual(PEAK_GAIN[name]);
    expect(peak).toBeLessThanOrEqual(0.12);
    expect(peak * MASTER_GAIN).toBeLessThanOrEqual(0.05);
  });

  it("uses no audio element, no fetch and no storage", () => {
    const createElement = vi.spyOn(document, "createElement");
    const fetchSpy = vi.fn();
    vi.stubGlobal("fetch", fetchSpy);
    const setItem = vi.spyOn(Storage.prototype, "setItem");
    const sound = controller();
    sound.turnOn();
    for (const name of SOUNDS) {
      sound.play(name);
    }
    sound.dispose();
    expect(createElement).not.toHaveBeenCalledWith("audio");
    expect(fetchSpy).not.toHaveBeenCalled();
    expect(setItem).not.toHaveBeenCalled();
  });

  it("swallows an error from the audio engine", () => {
    const sound = controller();
    sound.turnOn();
    context().failOscillators = true;
    expect(() => {
      sound.play("creak");
      sound.play("chime");
      sound.play("thump");
    }).not.toThrow();
  });
});

describe("stopping", () => {
  it("stopAll stops and disconnects every playing source, once", () => {
    const sound = controller();
    sound.turnOn();
    sound.play("creak");
    sound.play("whoosh");
    sound.play("chime");
    const sources = context().sources;
    expect(sources).toHaveLength(4);
    sound.stopAll();
    for (const source of sources) {
      expect(source.stopped.length).toBe(2);
      expect(source.disconnectCount).toBeGreaterThanOrEqual(1);
    }
    sound.stopAll();
    for (const source of sources) {
      expect(source.stopped.length).toBe(2);
    }
  });

  it("a sound that ends by itself is stopped once and not again by stopAll", () => {
    const sound = controller();
    sound.turnOn();
    sound.play("thump");
    const osc = context().oscillators[0];
    expect(osc?.onended).toBeTypeOf("function");
    osc?.onended?.();
    const stops = osc?.stopped.length ?? 0;
    sound.stopAll();
    expect(osc?.stopped.length).toBe(stops);
  });

  it("turnOff stops every sound, reports off and keeps the context for later", () => {
    const sound = controller();
    sound.turnOn();
    sound.play("creak");
    const osc = context().oscillators[0];
    sound.turnOff();
    expect(osc?.stopped.length).toBeGreaterThan(1);
    expect(sound.isOn()).toBe(false);
    expect(context().closeCalls).toBe(0);
    expect(sound.turnOn()).toBe(true);
    expect(FakeAudioContext.instances).toHaveLength(1);
  });

  it("dispose stops everything, closes the context and goes back to off", () => {
    const sound = controller();
    sound.turnOn();
    sound.play("creak");
    sound.play("chime");
    const ctx = context();
    const sources = ctx.sources;
    sound.dispose();
    expect(ctx.closeCalls).toBe(1);
    for (const source of sources) {
      expect(source.stopped.length).toBeGreaterThan(1);
    }
    expect(sound.isOn()).toBe(false);
    sound.play("creak");
    expect(ctx.oscillators).toHaveLength(3);
  });

  it("dispose is idempotent and the controller can be turned on again (StrictMode safe)", () => {
    const sound = controller();
    sound.turnOn();
    const first = context();
    sound.dispose();
    sound.dispose();
    expect(first.closeCalls).toBe(1);
    expect(sound.turnOn()).toBe(true);
    expect(FakeAudioContext.instances).toHaveLength(2);
    expect(FakeAudioContext.instances[1]?.closeCalls).toBe(0);
  });
});

describe("subscribe", () => {
  it("notifies on turnOn and turnOff, and stops notifying after unsubscribe", () => {
    const sound = controller();
    const listener = vi.fn();
    const unsubscribe = sound.subscribe(listener);
    sound.turnOn();
    expect(listener).toHaveBeenCalledTimes(1);
    sound.turnOff();
    expect(listener).toHaveBeenCalledTimes(2);
    sound.turnOff();
    expect(listener).toHaveBeenCalledTimes(2);
    unsubscribe();
    sound.turnOn();
    expect(listener).toHaveBeenCalledTimes(2);
  });
});
