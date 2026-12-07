import { Navigate, Route, Routes } from 'react-router-dom';
import { RequireAuth } from '@/auth/RequireAuth';
import { RoleGate } from '@/auth/RoleGate';
import { AppLayout } from '@/layout/AppLayout';
import { AppraiserConsolePage } from '@/pages/AppraiserConsolePage';
import { CertificatePage } from '@/pages/CertificatePage';
import { CustomerOfferPage } from '@/pages/CustomerOfferPage';
import { DashboardPage } from '@/pages/DashboardPage';
import { LoginPage } from '@/pages/LoginPage';
import { OrchestrationPage } from '@/pages/OrchestrationPage';
import { PlaceholderPage } from '@/pages/PlaceholderPage';
import { ServiceLanePage } from '@/pages/ServiceLanePage';
import { VehicleAppraisalPage } from '@/pages/VehicleAppraisalPage';
import { VerifyPage } from '@/pages/VerifyPage';

export function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      {/* Public screens: reachable from a customer link or a certificate QR code, no session. */}
      <Route path="/offer/:token" element={<CustomerOfferPage />} />
      <Route path="/verify/:id" element={<VerifyPage />} />
      <Route path="/certificates/:id" element={<CertificatePage />} />

      <Route
        path="/"
        element={
          <RequireAuth>
            <AppLayout />
          </RequireAuth>
        }
      >
        <Route index element={<Navigate to="/appraisals" replace />} />
        <Route path="appraisals" element={<AppraiserConsolePage />} />
        <Route path="vehicles/:vin" element={<VehicleAppraisalPage />} />
        <Route path="service-lane" element={<ServiceLanePage />} />
        <Route
          path="dashboard"
          element={
            <RoleGate roles={['MANAGER', 'ADMIN']}>
              <DashboardPage />
            </RoleGate>
          }
        />
        <Route path="orchestration" element={<OrchestrationPage />} />
        <Route
          path="admin"
          element={
            <RoleGate roles={['ADMIN']}>
              <PlaceholderPage title="Admin" description="Users, demo data and audit trail." />
            </RoleGate>
          }
        />
      </Route>

      <Route path="*" element={<Navigate to="/appraisals" replace />} />
    </Routes>
  );
}
