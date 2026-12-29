import type { Server } from "./api";

export const options = (servers: Server[]) => servers.flatMap((server) => server.chat.map((model) => ({ key: `${server.id} ${model}`, label: `${model} in ${server.name}` })));
export const split = (value: string) => ({ place: value.slice(0, value.indexOf(" ")), model: value.slice(value.indexOf(" ") + 1) });

export function ModelPicker({ servers, value, onChange }: { servers: Server[]; value: string; onChange: (value: string) => void }) {
  return (
    <label>
      AI model
      <select value={value} required onChange={(event) => onChange(event.target.value)}>
        <option value="" disabled>Choose a model</option>
        {options(servers).map((item) => <option key={item.key} value={item.key}>{item.label}</option>)}
      </select>
    </label>
  );
}

export const NeedsModel = () => (
  <p>To read your own text, start <strong>LM Studio</strong> or <strong>Ollama</strong> with a model on this computer, then reload this page. The examples work without one.</p>
);
