import React from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AppProvider, useApp } from './contexts/AppContext';
import { LandingPage } from './pages/LandingPage';
import { LoginPage, RegisterPage } from './pages/AuthPages';
import { MarketPricesPage } from './pages/MarketPricesPage';
import { VoiceAgentStudio } from './pages/VoiceAgentStudio';
import { LiveAuctionDashboard } from './pages/LiveAuctionDashboard';
import { ConferenceRoomPage } from './pages/ConferenceRoomPage';
import { DealVerifyPage } from './pages/DealVerifyPage';
import { FarmerDashboard } from './pages/FarmerDashboard';
import { BuyerDashboard } from './pages/BuyerDashboard';
import { CoordinatorDashboard } from './pages/CoordinatorDashboard';
import { AdminDashboard } from './pages/AdminDashboard';
import { UserRole } from './types';

const ProtectedRoute: React.FC<{ roles: UserRole[]; children: React.ReactElement }> = ({ roles, children }) => {
  const { user, authLoading } = useApp();
  if (authLoading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-canvas text-sm font-semibold text-forest">
        Loading RythuSaarathi...
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace />;
  if (!roles.includes(user.role)) {
    const dest =
      user.role === 'admin'
        ? '/admin'
        : user.role === 'buyer'
        ? '/buyer'
        : user.role === 'fpo_coordinator'
        ? '/coordinator'
        : '/farmer';
    return <Navigate to={dest} replace />;
  }
  return children;
};

export const App: React.FC = () => (
  <AppProvider>
    <BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <Routes>
        <Route path="/" element={<LandingPage />} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/register" element={<RegisterPage />} />
        <Route path="/market-prices" element={<MarketPricesPage />} />
        <Route path="/voice" element={<VoiceAgentStudio />} />
        <Route path="/voice-demo" element={<VoiceAgentStudio />} />
        <Route path="/voice/buyer/:auctionId/:buyerId" element={<VoiceAgentStudio />} />
        <Route path="/live" element={<LiveAuctionDashboard />} />
        <Route path="/conference/:dealId" element={<ConferenceRoomPage />} />
        <Route path="/deals/verify/:tokenCode" element={<DealVerifyPage />} />

        <Route
          path="/farmer/*"
          element={
            <ProtectedRoute roles={['farmer', 'admin']}>
              <FarmerDashboard />
            </ProtectedRoute>
          }
        />
        <Route
          path="/buyer/*"
          element={
            <ProtectedRoute roles={['buyer', 'admin']}>
              <BuyerDashboard />
            </ProtectedRoute>
          }
        />
        <Route
          path="/coordinator/*"
          element={
            <ProtectedRoute roles={['fpo_coordinator', 'admin']}>
              <CoordinatorDashboard />
            </ProtectedRoute>
          }
        />
        <Route
          path="/admin/*"
          element={
            <ProtectedRoute roles={['admin']}>
              <AdminDashboard />
            </ProtectedRoute>
          }
        />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  </AppProvider>
);

export default App;
