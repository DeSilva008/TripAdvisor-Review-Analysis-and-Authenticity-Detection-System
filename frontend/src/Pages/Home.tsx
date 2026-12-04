import React from 'react';
import SearchBar from '../Components/SearchBar';
import backgroundImage from '../assets/Tourism.png';
import "./Home.css";

const Home: React.FC = () => {
  return (
    <div className="page-wrapper" style={{ backgroundImage: `url(${backgroundImage})` }}>
      <div className="home-titles">
        <h1>Sri Lankan Tourist Hotels</h1>
        <p>Understand What Guests Really Says</p>
      </div>
      <SearchBar />
    </div>
  );
};

export default Home;
