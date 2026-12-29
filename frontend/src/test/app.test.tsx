import { render, screen, fireEvent } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import { AppProvider } from '../contexts/AppContext';
import { LandingPage } from '../pages/LandingPage';
import { LoginPage } from '../pages/AuthPages';
import { VoiceOrb } from '../components/VoiceOrb';
import { formatINR, formatKg, statusColor } from '../services/api';

describe('RythuBid AI frontend core', () => {
  it('formats INR and kg consistently', () => {
    expect(formatINR(328000)).toContain('3,28,000');
    expect(formatKg(2000)).toBe('2,000 kg');
    expect(statusColor('COMPLETED')).toContain('emerald');
    expect(statusColor('DISPUTED')).toContain('red');
  });

  it('renders voice-first RythuBid AI landing page and Telugu switch', () => {
    render(
      <AppProvider>
        <MemoryRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
          <LandingPage />
        </MemoryRouter>
      </AppProvider>
    );
    expect(screen.getByText(/Sell Your Harvest Through Your Voice\./i)).toBeInTheDocument();
    expect(screen.getByText(/Start AI Voice Conversation/i)).toBeInTheDocument();
    expect(screen.getByText(/Open Live Auction Dashboard/i)).toBeInTheDocument();

    const toggles = screen.getAllByLabelText(/Toggle language/i);
    fireEvent.click(toggles[0]);
    expect(screen.getByText(/మీ గొంతుతోనే మీ పంటను అమ్మండి\./)).toBeInTheDocument();
  });

  it('renders VoiceOrb accessible state label', () => {
    render(<VoiceOrb stage="listening" audioLevel={0.4} interactive />);
    expect(screen.getByRole('button', { name: /Listening/i })).toBeInTheDocument();
  });

  it('renders login page with demo account fill buttons', () => {
    render(
      <AppProvider>
        <MemoryRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
          <LoginPage />
        </MemoryRouter>
      </AppProvider>
    );
    expect(screen.getByText(/Farmer \(Tenali Teja Chilli\)/i)).toBeInTheDocument();
    fireEvent.click(screen.getByText(/Farmer \(Tenali Teja Chilli\)/i));
    const input = screen.getByPlaceholderText(/farmer@rythusaarathi\.demo/i) as HTMLInputElement;
    expect(input.value).toBe('farmer@rythusaarathi.demo');
  });
});
