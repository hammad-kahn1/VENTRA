import { create } from "zustand";
import { persist } from "zustand/middleware";

interface UiState {
  /** Desktop sidebar shows icons only when collapsed. */
  sidebarCollapsed: boolean;
  /** Mobile navigation drawer visibility. */
  mobileNavOpen: boolean;
  /** Ids of navigation groups the user has collapsed. */
  closedGroups: string[];
  toggleSidebar: () => void;
  setMobileNavOpen: (open: boolean) => void;
  toggleGroup: (id: string) => void;
}

export const useUiStore = create<UiState>()(
  persist(
    (set) => ({
      sidebarCollapsed: false,
      mobileNavOpen: false,
      closedGroups: [],
      toggleSidebar: () => set((state) => ({ sidebarCollapsed: !state.sidebarCollapsed })),
      setMobileNavOpen: (open) => set({ mobileNavOpen: open }),
      toggleGroup: (id) =>
        set((state) => ({
          closedGroups: state.closedGroups.includes(id)
            ? state.closedGroups.filter((group) => group !== id)
            : [...state.closedGroups, id],
        })),
    }),
    {
      name: "ventra-ui",
      // Rehydrated in AppShell after mount so server and client markup match.
      skipHydration: true,
      partialize: (state) => ({
        sidebarCollapsed: state.sidebarCollapsed,
        closedGroups: state.closedGroups,
      }),
    },
  ),
);
