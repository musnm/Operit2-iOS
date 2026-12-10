/**
 * Minimal stand-in for the host's Compose DSL types.
 *
 * The real declaration lives in the Operit2 source tree at
 * `types/v200/compose-dsl.d.ts` and is only resolvable when the package is
 * compiled inside that tree. This shim lets the package build standalone; the
 * members listed here are exactly the ones settings.ui.ts touches.
 */

export type ComposeNode = Record<string, unknown>;

/** Chainable modifier handle accepted by every UI builder. */
export interface ComposeModifier extends Record<string, unknown> {
  padding(...args: number[]): ComposeModifier;
  fillMaxWidth(): ComposeModifier;
  fillMaxSize(): ComposeModifier;
}

export interface ComposeDslContext {
  UI: Record<string, (...args: any[]) => ComposeNode>;
  Modifier: {
    padding(...args: number[]): ComposeModifier;
    fillMaxSize(): ComposeModifier;
    fillMaxWidth(): ComposeModifier;
    widthIn(min: number, max: number): ComposeModifier;
  };
  MaterialTheme: {
    colorScheme: Record<string, string>;
  };
  useState<T>(key: string, initial: T): [T, (value: T) => void];
  useEffect(key: string, effect: () => (() => void) | void, deps: unknown[]): void;
}
