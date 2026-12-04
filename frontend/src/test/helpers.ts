import { vi } from "vitest";
import { createApiClient } from "../api/client";
import { createSoundController } from "../audio/sound";
import { FakeAudioContextClass } from "./fakeAudio";

export type FetchMock = ReturnType<typeof vi.fn<typeof fetch>>;

/** A fetch mock whose handler gets the URL string and init. No real network is ever used. */
export function mockFetch(handler: (url: string, init: RequestInit) => Promise<Response>): FetchMock {
  return vi.fn<typeof fetch>((input, init) => handler(String(input), init ?? {}));
}

export function apiWith(fetchMock: FetchMock, timeoutMs?: number) {
  return createApiClient(timeoutMs === undefined ? { fetch: fetchMock } : { fetch: fetchMock, timeoutMs });
}

export interface Deferred<T> {
  promise: Promise<T>;
  resolve: (value: T) => void;
  reject: (reason: unknown) => void;
}

export function deferred<T>(): Deferred<T> {
  let resolve!: (value: T) => void;
  let reject!: (reason: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

/** The URLs of every call made to a fetch mock, in order. */
export function calledUrls(fetchMock: FetchMock): string[] {
  return fetchMock.mock.calls.map(([input]) => String(input));
}

/** A real sound controller on a fake AudioContext: nothing is heard and nothing is created until turnOn(). */
export function fakeSound(reducedMotion = false) {
  return createSoundController({
    audioContext: FakeAudioContextClass,
    reducedMotion: () => reducedMotion,
    random: () => 0.5,
  });
}
