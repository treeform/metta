export type FeedbackTargetDraft = {
  pageRoute: string;
  pageUrl: string;
  selector: string;
  targetText?: string;
  rectX: number;
  rectY: number;
  rectWidth: number;
  rectHeight: number;
  viewportWidth: number;
  viewportHeight: number;
};

function roundRect(rect: DOMRect | DOMRectReadOnly) {
  return {
    rectX: Math.round(rect.left),
    rectY: Math.round(rect.top),
    rectWidth: Math.round(rect.width),
    rectHeight: Math.round(rect.height),
    viewportWidth: Math.round(window.innerWidth),
    viewportHeight: Math.round(window.innerHeight),
  };
}

function getElementText(element: HTMLElement): string {
  if (
    element instanceof HTMLInputElement ||
    element instanceof HTMLTextAreaElement
  ) {
    return element.value;
  }

  if (element instanceof HTMLSelectElement) {
    return element.selectedOptions[0]?.text ?? element.value;
  }

  if (element.dataset.feedbackTextEditAfter !== undefined) {
    return element.dataset.feedbackTextEditAfter;
  }

  return element.textContent?.trim() ?? "";
}

function isUniqueSelector(selector: string): boolean {
  return document.querySelectorAll(selector).length === 1;
}

export function buildFeedbackSelector(element: Element): string {
  const segments: string[] = [];
  let current: Element | null = element;

  while (current && current !== document.documentElement) {
    const currentElement = current as HTMLElement;
    if (currentElement.id) {
      const selector = `#${CSS.escape(currentElement.id)}`;
      if (isUniqueSelector(selector)) {
        segments.unshift(selector);
        return segments.join(" > ");
      }
    }

    const tagName = currentElement.tagName.toLowerCase();
    const parent: HTMLElement | null = currentElement.parentElement;
    if (!parent) {
      segments.unshift(tagName);
      return segments.join(" > ");
    }

    const sameTagSiblings = Array.from(parent.children).filter(
      (candidate: Element) => candidate.tagName === currentElement.tagName,
    );
    const siblingIndex = sameTagSiblings.indexOf(currentElement) + 1;
    segments.unshift(`${tagName}:nth-of-type(${siblingIndex})`);
    const selector = segments.join(" > ");
    if (isUniqueSelector(selector)) {
      return selector;
    }

    current = parent;
  }

  return segments.join(" > ");
}

export function resolveFeedbackElement(selector: string): HTMLElement | null {
  const element = document.querySelector(selector);
  return element instanceof HTMLElement ? element : null;
}

export function buildFeedbackTargetDraft(
  element: HTMLElement,
  pageRoute: string,
): FeedbackTargetDraft {
  return {
    pageRoute,
    pageUrl: window.location.href,
    selector: buildFeedbackSelector(element),
    targetText: getElementText(element) || undefined,
    ...roundRect(element.getBoundingClientRect()),
  };
}

export function getFeedbackTargetText(element: HTMLElement): string {
  return getElementText(element);
}

export function isFeedbackTextEditable(element: HTMLElement): boolean {
  if (
    element instanceof HTMLTextAreaElement ||
    element instanceof HTMLSelectElement
  ) {
    return true;
  }

  if (element instanceof HTMLInputElement) {
    return ![
      "button",
      "checkbox",
      "file",
      "hidden",
      "image",
      "radio",
      "submit",
    ].includes(element.type);
  }

  if (element.dataset.feedbackTextEditAfter !== undefined) {
    return true;
  }

  return (
    element.childElementCount === 0 && getElementText(element).trim().length > 0
  );
}

export function findFeedbackTargetElement(
  start: HTMLElement,
  widgetRoot: HTMLElement | null,
): HTMLElement | null {
  const current = start;

  if (widgetRoot?.contains(current)) {
    return null;
  }

  if (current === document.body || current === document.documentElement) {
    return null;
  }

  return current;
}
