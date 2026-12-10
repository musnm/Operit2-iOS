/**
 * Minimal CommonJS globals.
 *
 * The package has no @types/node (the host supplies the module system), but
 * modules export through `module.exports` / `exports`, which the runtime reads.
 * Declaring only what is used keeps this honest.
 */
declare const module: { exports: Record<string, unknown> };
declare const exports: Record<string, unknown>;
declare const require: (id: string) => any;
