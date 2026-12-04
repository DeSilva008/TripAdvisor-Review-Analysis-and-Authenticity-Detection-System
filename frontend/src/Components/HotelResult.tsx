import React from 'react';
import { Utensils, BedDouble, HeartHandshake } from 'lucide-react';
import "./HotelResult.css";

interface SummaryBoxData {
  id: string;
  title: string;
  icon: React.ReactNode;
  summary: string;
  badgeClass: string;
}

interface HotelResultProps {
  name?: string;
  foodSummary?: string;
  accommodationSummary?: string;
  serviceSummary?: string;
}

const HotelResult: React.FC<HotelResultProps> = ({
  name = "Avani Kalutara Resort",
  foodSummary = "Guests praise the vibrant dining options, highlighting the fresh ocean seafood, authentic Sri Lankan spices, and excellent breakfast buffets. Guests praise the vibrant dining options, highlighting the fresh ocean seafood, authentic Sri Lankan spices, and excellent breakfast buffets.",
  accommodationSummary = "Spacious and modern rooms offering beautiful river and ocean views, equipped with luxury bedding, clean amenities, and private balconies.",
  serviceSummary = "Remarkable customer service with friendly, helpful staff who ensure a seamless check-in and provide attentive care throughout the stay.",
}) => {
  const summaryBoxes: SummaryBoxData[] = [
    {
      id: "food",
      title: "Food Summary",
      icon: <Utensils size={18} />,
      summary: foodSummary,
      badgeClass: "badge--food",
    },
    {
      id: "accommodation",
      title: "Accommodation Summary",
      icon: <BedDouble size={18} />,
      summary: accommodationSummary,
      badgeClass: "badge--accommodation",
    },
    {
      id: "service",
      title: "Customer Service Summary",
      icon: <HeartHandshake size={18} />,
      summary: serviceSummary,
      badgeClass: "badge--service",
    },
  ];

  return (
    <div className="hotel-result">
      <div className="hotel-result__card">
        <h2 className="hotel-result__name">{name}</h2>
        
        <div className="hotel-result__grid">
          {summaryBoxes.map((box) => (
            <div key={box.id} className="summary-card">
              <div className="summary-card__header">
                <div className="summary-card__title-group">
                  <div className={`summary-card__icon-wrapper ${box.badgeClass}`}>
                    {box.icon}
                  </div>
                  <h3 className="summary-card__title">{box.title}</h3>
                </div>
              </div>
              <p className="summary-card__text">{box.summary}</p>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};

export default HotelResult;