import React from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import "./Header.css";

const Header: React.FC = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const isResultPage = location.pathname === '/results';

  return (
    <header className="header-banner">
      {isResultPage && (
        <button className="header-banner__back-button" onClick={() => navigate('/')}>
          <span className="back-arrow">←</span>
          <span>Back</span>
        </button>
      )}
      <div className="header-banner__content">
        <h1 className="header-banner__title">
          Sri Lankan Tourist Hotels
        </h1>
        <p className="header-banner__subtitle">
          Understand What Guests Really Says
        </p>
      </div>
    </header>
  );
}

export default Header;
