import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Search, X } from "lucide-react";
import "./SearchBar.css";

const SearchBar = () => {
  const [url, setUrl] = useState<string>("");
  const navigate = useNavigate();

  const handleSubmit = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const trimmed = url.trim();
    if (trimmed) {
      navigate(`/results?url=${encodeURIComponent(trimmed)}`);
    }
  };

  const handleClear = () => {
    setUrl("");
  };

  return (
    <div className="search-bar">
      <div className="search-bar__card">
        <form onSubmit={handleSubmit}>
          <label htmlFor="hotel-url-input" className="search-bar__label">
          Hotel URL
          </label>
          <div className="search-bar__input-wrapper">
            <input
              id="hotel-url-input"
              type="url"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              placeholder="Paste Hotel URL from Trip Advisor Here"
              title="Hotel URL"
              className="search-bar__input"
              required
            />
            {url && (
              <button
                type="button"
                onClick={handleClear}
                className="search-bar__clear-button"
                aria-label="Clear input"
              >
                <X size={18} />
              </button>
            )}
            <button
              type="submit"
              className="search-bar__button"
              aria-label="Search"
            >
              <Search size={20} />
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};

export default SearchBar;
