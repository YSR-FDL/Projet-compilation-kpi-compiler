import { useEffect, useState } from "react";
import { ask, type AskResult } from "./api/client";

export default function App() {
  const [result, setResult] = useState<AskResult | null>(null);
  useEffect(() => { ask("masse salariale par département").then(setResult); }, []);
  return <pre>{JSON.stringify(result, null, 2)}</pre>;
}