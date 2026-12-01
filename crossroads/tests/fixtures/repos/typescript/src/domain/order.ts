import express from 'express';
import { bill } from '@/billing/invoice';

export interface Repo { get(id: string): Order; }
export abstract class Base {}
export class Order extends Base {}
export enum Status { Open, Closed }
type Id = string;

// import { nope } from './commented-out';
const note = "import x from 'in-a-string'";
export const app = express();
