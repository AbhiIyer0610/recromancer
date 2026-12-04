interface LiveRegionProps {
  message: string;
}

/**
 * The only live region on the page. It stays mounted so screen readers register it before its
 * text changes. Cards carry no aria-live and no role="alert", which avoids double announcements.
 */
export function LiveRegion({ message }: LiveRegionProps) {
  return (
    <div className="visually-hidden" role="status" aria-live="polite" aria-atomic="true">
      {message}
    </div>
  );
}
