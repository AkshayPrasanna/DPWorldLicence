import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { ApiError, api } from "./client";
import type { DocumentState, LicenceValues } from "./types";

export const keys = {
  document: (id: string) => ["document", id] as const,
  chat: (id: string) => ["chat", id] as const,
  documents: ["documents"] as const,
};

export function useDocument(id: string | null) {
  return useQuery({
    queryKey: keys.document(id ?? ""),
    queryFn: () => api.getDocument(id as string),
    enabled: id !== null,
    // A 404 is final (deleted or expired); only retry transient failures.
    retry: (count, error) => !(error instanceof ApiError && error.status === 404) && count < 2,
  });
}

/** Upload and select both return the full document state, so seed the cache with it. */
function useSeedDocument() {
  const queryClient = useQueryClient();
  return (state: DocumentState) => {
    queryClient.setQueryData(keys.document(state.document.id), state);
    void queryClient.invalidateQueries({ queryKey: keys.documents }); // a new row for the sidebar
  };
}

export function useUpload(onDone: (state: DocumentState) => void) {
  const seed = useSeedDocument();
  return useMutation({
    mutationFn: api.upload,
    onSuccess: (state) => {
      seed(state);
      onDone(state);
    },
  });
}

export function useSelectLicence(documentId: string, onDone: (state: DocumentState) => void) {
  const seed = useSeedDocument();
  return useMutation({
    mutationFn: (index: number) => api.select(documentId, index),
    onSuccess: (state) => {
      seed(state);
      onDone(state);
    },
  });
}

export function useSaveRecord(documentId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (args: { values: LicenceValues; acknowledged: boolean }) =>
      api.save(documentId, args.values, args.acknowledged),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: keys.document(documentId) });
      void queryClient.invalidateQueries({ queryKey: keys.documents });
    },
  });
}

export function useDeleteDocument() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: api.deleteDocument,
    onSuccess: (_data, id) => {
      queryClient.removeQueries({ queryKey: keys.document(id) });
      queryClient.removeQueries({ queryKey: keys.chat(id) });
      void queryClient.invalidateQueries({ queryKey: keys.documents });
    },
  });
}

/** Everything uploaded in this session: drafts and saved licences, newest first. */
export function useDocuments() {
  return useQuery({ queryKey: keys.documents, queryFn: api.listDocuments });
}

export function useChatHistory(documentId: string) {
  return useQuery({ queryKey: keys.chat(documentId), queryFn: () => api.chatHistory(documentId) });
}

/** Ask across every saved licence. Answers are not stored: each question stands alone. */
export function useAskLibrary() {
  return useMutation({ mutationFn: (question: string) => api.askLibrary(question) });
}

export function useAsk(documentId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (question: string) => api.ask(documentId, question),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: keys.chat(documentId) }),
  });
}
