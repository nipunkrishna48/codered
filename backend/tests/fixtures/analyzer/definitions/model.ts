export interface Shape {
  area(): number;
  kind: string;
}

export type Alias = string | number;

export enum Dir { Up, Down }

export function pick(a: string): string;
export function pick(a: number): number;
export function pick(a: string | number) { return a; }

export class Impl implements Shape {
  kind = "x";
  private secret: number = 1;
  area(): number;
  area(prefix: string): number;
  area(prefix?: string): number { return prefix ? 1 : 0; }
}

export const fn = (a: number, b?: string, ...rest: number[]): void => {};
