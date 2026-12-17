/**
 * Celular ou tablet? A maratona (individual ou em equipe) só pode ser feita em computador ou notebook.
 *
 * Sinais, do mais forte ao mais fraco:
 * - `navigator.userAgentData.mobile` (Chrome/Edge);
 * - User-Agent de celular/tablet (Android, iPhone, iPad...);
 * - iPad com iPadOS se apresenta como "Macintosh", mas tem tela de toque;
 * - "modo computador" do navegador do celular: troca o User-Agent, mas a tela continua sendo só
 *   de toque, sem mouse nem touchpad (`any-pointer: fine` falso).
 * Notebook com tela de toque tem touchpad/mouse: passa.
 */
export function ehCelularOuTablet(): boolean {
  if (typeof window === "undefined") return false;
  const nav = navigator as Navigator & { userAgentData?: { mobile?: boolean } };
  if (nav.userAgentData?.mobile) return true;
  const ua = nav.userAgent || "";
  if (/Mobi|Android|iPhone|iPad|iPod|Windows Phone|webOS|BlackBerry|Opera Mini/i.test(ua)) return true;
  if (/Macintosh/.test(ua) && nav.maxTouchPoints > 1) return true; // iPadOS
  const soToque = nav.maxTouchPoints > 0 && !window.matchMedia("(any-pointer: fine)").matches;
  return soToque;
}
