// Synthesised sound with WebAudio only: no audio files, no elements, no network, no storage.
// Nothing is created at import or at construction. The AudioContext is created inside
// turnOn(), which the caller runs from a click handler (a user gesture).

import { prefersReducedMotion } from "../motion";

export type SoundName = "creak" | "whoosh" | "chime" | "thump";

export interface SoundController {
  /** An AudioContext class exists. Looked up each time, so a late polyfill is seen. */
  readonly supported: boolean;
  /** The user's choice, and not reduced motion. */
  isOn(): boolean;
  /** Creates the AudioContext on first use. Returns whether sound is now on. */
  turnOn(): boolean;
  /** Stops every sound and switches sound off. Keeps the context for a later turnOn. */
  turnOff(): void;
  /** Plays a sound. Does nothing unless sound is on, supported and motion is not reduced. */
  play(sound: SoundName): void;
  stopAll(): void;
  /** Stops everything, closes the context and returns to the initial off state. Idempotent. */
  dispose(): void;
  subscribe(listener: () => void): () => void;
}

type AudioContextClass = new () => AudioContext;

export interface SoundOptions {
  /** The AudioContext class, or null for "none". Defaults to the global class, looked up lazily. */
  audioContext?: AudioContextClass | null;
  reducedMotion?: () => boolean;
  random?: () => number;
}

/** Everything goes through one master gain, so the whole page stays quiet. */
export const MASTER_GAIN = 0.4;

/** Peak gain of each sound before the master gain. */
export const PEAK_GAIN: Readonly<Record<SoundName, number>> = {
  creak: 0.05,
  whoosh: 0.06,
  chime: 0.05,
  thump: 0.12,
};

interface Voice {
  sources: AudioScheduledSourceNode[];
  nodes: AudioNode[];
}

type Builder = (ctx: AudioContext, out: AudioNode, random: () => number) => Voice;

function globalAudioContext(): AudioContextClass | null {
  const scope = globalThis as unknown as {
    AudioContext?: AudioContextClass;
    webkitAudioContext?: AudioContextClass;
  };
  return scope.AudioContext ?? scope.webkitAudioContext ?? null;
}

/** A door that has not been oiled: a jittery sawtooth through a sweeping band-pass, about 1 s. */
const creak: Builder = (ctx, out, random) => {
  const t = ctx.currentTime;
  const duration = 1;
  const osc = ctx.createOscillator();
  osc.type = "sawtooth";
  osc.frequency.setValueAtTime(70 + random() * 10, t);
  for (let i = 1; i <= 10; i += 1) {
    osc.frequency.linearRampToValueAtTime(75 + random() * 60, t + (duration * i) / 10);
  }
  const filter = ctx.createBiquadFilter();
  filter.type = "bandpass";
  filter.Q.value = 8;
  filter.frequency.setValueAtTime(400, t);
  filter.frequency.linearRampToValueAtTime(1400, t + duration * 0.5);
  filter.frequency.linearRampToValueAtTime(500, t + duration);
  const gain = ctx.createGain();
  gain.gain.setValueAtTime(0, t);
  gain.gain.linearRampToValueAtTime(PEAK_GAIN.creak, t + 0.08);
  gain.gain.linearRampToValueAtTime(0, t + duration);
  osc.connect(filter);
  filter.connect(gain);
  gain.connect(out);
  osc.start(t);
  osc.stop(t + duration);
  return { sources: [osc], nodes: [osc, filter, gain] };
};

/** Wind: noise through a band-pass that rises and falls. */
const whoosh: Builder = (ctx, out, random) => {
  const t = ctx.currentTime;
  const duration = 1.2;
  const length = Math.max(1, Math.floor(ctx.sampleRate * duration));
  const buffer = ctx.createBuffer(1, length, ctx.sampleRate);
  const samples = buffer.getChannelData(0);
  for (let i = 0; i < length; i += 1) {
    samples[i] = random() * 2 - 1;
  }
  const source = ctx.createBufferSource();
  source.buffer = buffer;
  const filter = ctx.createBiquadFilter();
  filter.type = "bandpass";
  filter.Q.value = 1.5;
  filter.frequency.setValueAtTime(300, t);
  filter.frequency.linearRampToValueAtTime(1200, t + duration * 0.5);
  filter.frequency.linearRampToValueAtTime(400, t + duration);
  const gain = ctx.createGain();
  gain.gain.setValueAtTime(0, t);
  gain.gain.linearRampToValueAtTime(PEAK_GAIN.whoosh, t + duration * 0.4);
  gain.gain.linearRampToValueAtTime(0, t + duration);
  source.connect(filter);
  filter.connect(gain);
  gain.connect(out);
  source.start(t);
  source.stop(t + duration);
  return { sources: [source], nodes: [source, filter, gain] };
};

/** A soft two-note chime that fades out. */
const chime: Builder = (ctx, out) => {
  const t = ctx.currentTime;
  const duration = 0.9;
  const gain = ctx.createGain();
  gain.gain.setValueAtTime(0.0001, t);
  gain.gain.linearRampToValueAtTime(PEAK_GAIN.chime, t + 0.02);
  gain.gain.exponentialRampToValueAtTime(0.0001, t + duration);
  gain.connect(out);
  const sources: AudioScheduledSourceNode[] = [];
  for (const frequency of [880, 1318.5]) {
    const osc = ctx.createOscillator();
    osc.type = "sine";
    osc.frequency.setValueAtTime(frequency, t);
    osc.connect(gain);
    osc.start(t);
    osc.stop(t + duration);
    sources.push(osc);
  }
  return { sources, nodes: [...sources, gain] };
};

/** A low thump: a sine that drops in pitch and dies quickly. */
const thump: Builder = (ctx, out) => {
  const t = ctx.currentTime;
  const osc = ctx.createOscillator();
  osc.type = "sine";
  osc.frequency.setValueAtTime(110, t);
  osc.frequency.exponentialRampToValueAtTime(45, t + 0.25);
  const gain = ctx.createGain();
  gain.gain.setValueAtTime(0, t);
  gain.gain.linearRampToValueAtTime(PEAK_GAIN.thump, t + 0.01);
  gain.gain.exponentialRampToValueAtTime(0.0001, t + 0.35);
  osc.connect(gain);
  gain.connect(out);
  osc.start(t);
  osc.stop(t + 0.35);
  return { sources: [osc], nodes: [osc, gain] };
};

const BUILDERS: Readonly<Record<SoundName, Builder>> = { creak, whoosh, chime, thump };

interface ActiveSound {
  stop(): void;
}

export function createSoundController(options: SoundOptions = {}): SoundController {
  const random = options.random ?? Math.random;
  const isReduced = options.reducedMotion ?? prefersReducedMotion;
  const resolveClass = (): AudioContextClass | null =>
    options.audioContext !== undefined ? options.audioContext : globalAudioContext();

  let context: AudioContext | null = null;
  let master: GainNode | null = null;
  let wanted = false;
  const active = new Set<ActiveSound>();
  const listeners = new Set<() => void>();

  function emit(): void {
    for (const listener of [...listeners]) {
      listener();
    }
  }

  function track(voice: Voice): void {
    let finished = false;
    const sound: ActiveSound = {
      stop() {
        if (finished) {
          return;
        }
        finished = true;
        active.delete(sound);
        for (const source of voice.sources) {
          try {
            source.stop();
          } catch {
            // Already stopped or never started: nothing to do.
          }
        }
        for (const node of voice.nodes) {
          try {
            node.disconnect();
          } catch {
            // Already disconnected.
          }
        }
      },
    };
    active.add(sound);
    for (const source of voice.sources) {
      source.onended = () => {
        sound.stop();
      };
    }
  }

  function stopAll(): void {
    for (const sound of [...active]) {
      sound.stop();
    }
    active.clear();
  }

  return {
    get supported() {
      return resolveClass() !== null;
    },
    isOn() {
      return wanted && !isReduced();
    },
    turnOn() {
      if (isReduced()) {
        return false;
      }
      const ContextClass = resolveClass();
      if (ContextClass === null) {
        return false;
      }
      if (context === null) {
        try {
          const created = new ContextClass();
          const gain = created.createGain();
          gain.gain.value = MASTER_GAIN;
          gain.connect(created.destination);
          context = created;
          master = gain;
        } catch {
          return false;
        }
      }
      if (context.state === "suspended") {
        void context.resume().catch(() => undefined);
      }
      wanted = true;
      emit();
      return true;
    },
    turnOff() {
      const was = wanted;
      wanted = false;
      stopAll();
      if (was) {
        emit();
      }
    },
    play(sound) {
      if (!wanted || context === null || master === null || isReduced()) {
        return;
      }
      try {
        track(BUILDERS[sound](context, master, random));
      } catch {
        // A sound that fails is not worth breaking the page for.
      }
    },
    stopAll,
    dispose() {
      const was = wanted;
      stopAll();
      wanted = false;
      if (context !== null) {
        void context.close().catch(() => undefined);
      }
      context = null;
      master = null;
      if (was) {
        emit();
      }
    },
    subscribe(listener) {
      listeners.add(listener);
      return () => {
        listeners.delete(listener);
      };
    },
  };
}
