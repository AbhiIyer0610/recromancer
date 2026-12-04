import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import type { ApiClient } from "./api/client";
import type { AskResponse } from "./api/types";
import { createSoundController, type SoundController } from "./audio/sound";
import { AbstainedCard } from "./components/AbstainedCard";
import { AnswerCard } from "./components/AnswerCard";
import { Backdrop } from "./components/Backdrop";
import { CaseFile } from "./components/CaseFile";
import { EmptyState } from "./components/EmptyState";
import { ErrorCard } from "./components/ErrorCard";
import { Floaters } from "./components/Floaters";
import { Hero } from "./components/Hero";
import { HowItWorks } from "./components/HowItWorks";
import { LiveRegion } from "./components/LiveRegion";
import { Mist } from "./components/Mist";
import { NavBar, type Page } from "./components/NavBar";
import { OuijaLoading } from "./components/OuijaLoading";
import { QuestionBox } from "./components/QuestionBox";
import { ReconstructionLabel } from "./components/ReconstructionLabel";
import { SoundToggle } from "./components/SoundToggle";
import { WhisperRow } from "./components/WhisperRow";
import { copy } from "./copy";
import { usePrefersReducedMotion } from "./motion";

type View =
  | { kind: "empty"; focusFirstExample: boolean }
  | { kind: "loading" }
  | { kind: "answered"; response: AskResponse }
  | { kind: "abstained" }
  | { kind: "error" }
  | { kind: "cleared" };

interface AppProps {
  api: ApiClient;
  /** Injected in tests. The default synthesises with WebAudio and creates nothing until turned on. */
  sound?: SoundController;
}

export default function App({ api, sound: injectedSound }: AppProps) {
  // The page (Home, How it works, Case file) and the Home view live in memory only: no URL, no
  // storage. A reload starts at Home with the Empty_State.
  const [page, setPage] = useState<Page>("home");
  const [view, setView] = useState<View>({ kind: "empty", focusFirstExample: false });
  const [draft, setDraft] = useState("");
  const [announcement, setAnnouncement] = useState("");
  const reducedMotion = usePrefersReducedMotion();
  const [sound] = useState<SoundController>(() => injectedSound ?? createSoundController());
  const soundOn = useSyncExternalStore(sound.subscribe, sound.isOn, () => false);
  const lastQuestion = useRef("");
  const pending = useRef(false);
  const controllerRef = useRef<AbortController | null>(null);
  const inputRef = useRef<HTMLInputElement | null>(null);
  const openerRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    return () => {
      controllerRef.current?.abort();
    };
  }, []);

  // Every sound stops when the page unmounts. dispose() is safe to repeat (StrictMode).
  useEffect(() => {
    return () => {
      sound.dispose();
    };
  }, [sound]);

  useEffect(() => {
    if (reducedMotion) {
      sound.stopAll();
    }
  }, [reducedMotion, sound]);

  const submit = useCallback(
    async (question: string): Promise<void> => {
      if (pending.current) {
        return;
      }
      pending.current = true;
      lastQuestion.current = question;
      const controller = new AbortController();
      controllerRef.current = controller;
      setAnnouncement("");
      setView({ kind: "loading" });
      sound.stopAll();
      sound.play("creak");
      try {
        const response = await api.askQuestion(question, controller.signal);
        if (controller.signal.aborted) {
          return;
        }
        sound.stopAll();
        if (response.status === "answered") {
          setView({ kind: "answered", response });
          setAnnouncement(`${copy.answerHeading} ${response.answer}`);
          sound.play("chime");
        } else {
          setView({ kind: "abstained" });
          setAnnouncement(copy.abstained);
          sound.play("whoosh");
        }
      } catch {
        // Aborted by Home or on unmount. Any other failure shows the friendly card, never raw text.
        if (!controller.signal.aborted) {
          sound.stopAll();
          setView({ kind: "error" });
          setAnnouncement(copy.error);
          sound.play("thump");
        }
      } finally {
        // A request that Home already replaced must not clear the flag of a newer one.
        if (controllerRef.current === controller) {
          pending.current = false;
        }
      }
    },
    [api, sound],
  );

  /** Home from any view: abort the pending request, stop sound and show the Empty_State. */
  const goHome = useCallback(() => {
    controllerRef.current?.abort();
    pending.current = false;
    sound.stopAll();
    setAnnouncement("");
    setView({ kind: "empty", focusFirstExample: false });
    setPage("home");
  }, [sound]);

  function openPanel(target: "how" | "case", opener: HTMLButtonElement): void {
    openerRef.current = opener;
    setPage(target);
  }

  /** Back to the seance: Home exactly as it was, and focus back on the button that opened the panel. */
  function backToSeance(): void {
    setPage("home");
    openerRef.current?.focus();
  }

  const isPending = view.kind === "loading";
  const showFooter = page !== "home" || view.kind !== "empty";

  function renderResult() {
    switch (view.kind) {
      case "empty":
        return (
          <EmptyState
            disabled={isPending}
            focusFirstExample={view.focusFirstExample}
            onPickExample={(question) => {
              setDraft(question);
              void submit(question);
            }}
          />
        );
      case "loading":
        return <OuijaLoading />;
      case "answered":
        return (
          <>
            <AnswerCard
              response={view.response}
              loadEvidence={(itemId, signal) => api.getEvidence(itemId, signal)}
            />
            <Mist />
          </>
        );
      case "abstained":
        return (
          <AbstainedCard
            onTryExample={() => {
              setView({ kind: "empty", focusFirstExample: true });
            }}
            onAskAgain={() => {
              setView({ kind: "cleared" });
              inputRef.current?.focus();
            }}
          />
        );
      case "error":
        return (
          <ErrorCard
            onRetry={() => {
              void submit(lastQuestion.current);
            }}
          />
        );
      case "cleared":
        return null;
    }
  }

  return (
    <>
      <Backdrop />
      <Floaters
        onPop={() => {
          sound.play("chime");
        }}
      />
      <div className="shell">
        <NavBar page={page} onHome={goHome} onOpen={openPanel}>
          <SoundToggle
            on={soundOn}
            supported={sound.supported && !reducedMotion}
            onToggle={() => {
              if (soundOn) {
                sound.turnOff();
              } else {
                sound.turnOn();
              }
            }}
          />
        </NavBar>
        <main>
          {page === "home" && (
            <>
              {view.kind === "empty" ? <Hero /> : <h1 className="visually-hidden">{copy.appName}</h1>}
              <QuestionBox
                value={draft}
                onChange={setDraft}
                onSubmit={(question) => {
                  void submit(question);
                }}
                pending={isPending}
                inputRef={inputRef}
              />
              <WhisperRow view={view.kind} />
              <div className="result-area">{renderResult()}</div>
            </>
          )}
          {page === "how" && <HowItWorks onBack={backToSeance} />}
          {page === "case" && <CaseFile onBack={backToSeance} />}
        </main>
        {showFooter && <ReconstructionLabel />}
      </div>
      <LiveRegion message={announcement} />
    </>
  );
}
