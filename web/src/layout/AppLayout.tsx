import { Outlet } from 'react-router-dom';
import { EventStreamProvider } from '@/features/orchestration/EventStreamContext';
import { ToastViewport } from '@/features/orchestration/ToastViewport';
import { SideNav } from './SideNav';
import { TopBar } from './TopBar';

export function AppLayout() {
  return (
    <EventStreamProvider>
      <div className="flex min-h-full">
        <SideNav />
        <div className="flex min-w-0 flex-1 flex-col">
          <TopBar />
          <main className="min-w-0 flex-1 overflow-y-auto">
            <div className="mx-auto w-full max-w-[1400px] px-6 py-6">
              <Outlet />
            </div>
          </main>
        </div>
        <ToastViewport />
      </div>
    </EventStreamProvider>
  );
}
