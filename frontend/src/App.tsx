import { useCallback, useEffect, useRef, useState } from "react";
import type { ApiClient } from "./api/client";
import type { AskResponse } from "./api/types";
import { AbstainedCard } from "./components/AbstainedCard";
import { AnswerCard } from "./components/AnswerCard";
import { ErrorCard } from "./components/ErrorCard";
import { EmptyState } from "./components/EmptyState";
import { copy } from "./copy";
import { Header } from "./components/Header";
import { LiveRegion } from "./components/LiveRegion";
import { LoadingState } from "./components/LoadingState";
import { QuestionBox } from "./components/QuestionBox";
import { ReconstructionLabel } from "./components/ReconstructionLabel";

type View =
  | { kind: "empty"; focusFirstExample: boolean }
  | { kind: "loading" }
  | { kind: "answered"; response: AskResponse }
  | { kind: "abstained" }
  | { kind: "error" }
  | { kind: "cleared" };

interface AppProps {
  api: ApiClient;
}

export default function App({ api }: AppProps) {
  const [view, setView] = useState<View>({ kind: "empty", focusFirstExample: false });
  const [draft, setDraft] = useState("");
  const [announcement, setAnnouncement] = useState("");
  const lastQuestion = useRef("");
  const pending = useRef(false);
  const controllerRef = useRef<AbortController | null>(null);
  const inputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    return () => {
      controllerRef.current?.abort();
    };
  }, []);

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
      try {
        const response = await api.askQuestion(question, controller.signal);
        if (controller.signal.aborted) {
          return;
        }
        if (response.status === "answered") {
          setView({ kind: "answered", response });
          setAnnouncement(`${copy.answerHeading} ${response.answer}`);
        } else {
          setView({ kind: "abstained" });
          setAnnouncement(copy.abstained);
        }
      } catch {
        // Aborted only on unmount. Any other failure shows the friendly card, never raw text.
        if (!controller.signal.aborted) {
          setView({ kind: "error" });
          setAnnouncement(copy.error);
        }
      } finally {
        pending.current = false;
      }
    },
    [api],
  );

  const isPending = view.kind === "loading";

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
        return <LoadingState />;
      case "answered":
        return (
          <AnswerCard
            response={view.response}
            loadEvidence={(itemId, signal) => api.getEvidence(itemId, signal)}
          />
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
    <main className="app">
      <Header />
      <QuestionBox
        value={draft}
        onChange={setDraft}
        onSubmit={(question) => {
          void submit(question);
        }}
        pending={isPending}
        inputRef={inputRef}
      />
      <div className="result-area">{renderResult()}</div>
      {view.kind !== "empty" && <ReconstructionLabel />}
      <LiveRegion message={announcement} />
    </main>
  );
}
