import type {
  AssistantMessage as BaseAssistantMessage,
  Message as BaseMessage,
  Model as BaseModel,
} from "@opencode/sdk/client";

type DistributiveOmit<T, K extends PropertyKey> = T extends unknown ? Omit<T, K> : never;

export type {
  Agent,
  AgentPartInput,
  Config,
  Event,
  FilePartInput,
  Part,
  Permission,
  Provider,
  Session,
  SubtaskPartInput,
  TextPartInput,
  Todo,
  UserMessage,
} from "@opencode/sdk/client";

export type Model = BaseModel & {
  variants?: Record<string, unknown>;
};

export type AssistantMessage = {
  id: string;
  role: "assistant";
  agent?: string;
  time?: {
    created?: number;
    completed?: number;
  };
  text?: string;
  createdAt?: string;
} & Partial<Omit<BaseAssistantMessage, "id" | "role" | "time">>;

export type Message = {
  id: string;
  role: BaseMessage["role"];
  agent?: string;
  time?: {
    created?: number;
    completed?: number;
  };
  text?: string;
  createdAt?: string;
} & Partial<DistributiveOmit<BaseMessage, "id" | "role" | "time">>;
