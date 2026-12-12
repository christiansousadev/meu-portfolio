import { useLayoutEffect, useRef } from "react";

const selectable = 'a[href],button:not([disabled]),input:not([disabled]),textarea:not([disabled]),select:not([disabled]),[tabindex="0"]';

export default function useDialogFocus(open, onClose, triggerRef) {
  const panel = useRef(null);
  const close = useRef(onClose);
  useLayoutEffect(() => { close.current = onClose; }, [onClose]);

  useLayoutEffect(() => {
    const dialog = panel.current;
    if (!open || !dialog) return undefined;
    const opener = triggerRef?.current || document.activeElement;
    const previousOverflow = document.body.style.overflow;
    const disabled = [];
    for (let node = dialog; node.parentElement; node = node.parentElement) {
      for (const sibling of node.parentElement.children) {
        if (sibling !== node && sibling instanceof HTMLElement && !sibling.inert) {
          sibling.inert = true;
          disabled.push(sibling);
        }
      }
      if (node.parentElement === document.body) break;
    }
    document.body.style.overflow = "hidden";
    const controls = () => [...dialog.querySelectorAll(selectable)].filter((el) => el.getClientRects().length);
    (controls()[0] || dialog).focus({ preventScroll: true });
    const handleKey = (event) => {
      if (event.key === "Escape") {
        event.preventDefault();
        close.current();
      }
      if (event.key === "Tab") {
        const buttons = controls();
        const first = buttons[0] || dialog;
        const last = buttons.at(-1) || dialog;
        if (event.shiftKey && document.activeElement === first) {
          event.preventDefault();
          last.focus();
        } else if (!event.shiftKey && document.activeElement === last) {
          event.preventDefault();
          first.focus();
        }
      }
    };
    dialog.addEventListener("keydown", handleKey);
    return () => {
      dialog.removeEventListener("keydown", handleKey);
      disabled.forEach((element) => { element.inert = false; });
      document.body.style.overflow = previousOverflow;
      // Return after React has restored DOM selection for this commit.
      queueMicrotask(() => {
        if (opener instanceof HTMLElement && opener.isConnected && !opener.closest("[inert]")) {
          opener.focus({ preventScroll: true });
        }
      });
    };
  }, [open, triggerRef]);
  return panel;
}
