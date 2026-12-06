"""The name pools of the players made from Lab runs (lab/players.py new_name): first names and surnames from many countries,
plain ASCII (a player's id is its name's slug) and one word each (the Game shows the last word under the shirt number).
Hundreds of each, so well over a hundred thousand combinations; new_name prefers a first name and a surname nobody has yet."""


def _words(text):
    return list(dict.fromkeys(text.split()))   # in order, each once


FIRST = _words("""
Aksel Albin Alva Arne Astrid Bastian Bjarne Bo Carl Casper Dag Ebba Edvin Einar Elin Emil Erik Frida Gustav Hanna Harald Ida
Ingrid Isak Jakob Jonas Karin Klara Lars Lene Linnea Lukas Magnus Maja Mats Mikkel Nora Ole Oskar Paul Rasmus Rune Selma Sigrid
Sven Tilde Tobias Tove Ulrik Vera Viggo Wilma Yrsa Felix Greta Henrik Johan Lotta Moritz Signe
Anders Birgit Dagny Eskil Folke Gunnar Halvard Hjalmar Inge Jens Kjell Leif Liv Malin Nils Odd Pernille Ragnar Solveig Stig
Terje Torben Trond Unni Vidar Ylva Aino Eero Ilmari Juho Kaisa Lauri Mikko Onni Pekka Sanna Tapio Ville
Anton Bruno Clemens Dominik Elias Fabian Finn Florian Frieda Hannes Jannik Jonte Kai Konrad Leni Lina Malte Mathis Nele Niklas
Ole Pia Quirin Ruben Sanne Thijs Valentin Wiebke Yannick Bram Daan Femke Jasper Joost Lieke Maarten Noud Sem Stijn Wout
Aidan Callum Ciaran Declan Eamon Ewan Fergus Harvey Jack Kieran Liam Mason Niall Owen Rhys Ronan Rory Seamus Tom Wyatt Zach
Abigail Bonnie Cara Darcy Eve Fiona Isla Kerry Molly Orla Poppy Rosie Sadie Tess Willa
Alessio Andrea Arturo Beppe Carlo Dario Davide Elio Enzo Fabio Gianni Ivo Lapo Leandro Livio Luca Marco Matteo Nico Ottavio
Pietro Renzo Rocco Sandro Tommaso Ugo Vito Alba Bianca Chiara Elena Giulia Ilaria Lucia Marta Noemi Sofia Viola
Alvaro Blas Cesar Diego Esteban Fermin Gael Hector Iker Javier Joaquin Lucas Mateo Nacho Oriol Pablo Quique Rafa Santi Unai
Xabi Ainhoa Carmen Iria Lola Nerea Paula Rocio Ximena Afonso Bernardo Duarte Goncalo Joao Martim Nuno Rui Tiago Vasco Ines Leonor
Adriano Caio Davi Edson Fabricio Gilberto Heitor Igor Jorginho Kaue Luan Murilo Otavio Rodrigo Thiago Wellington
Agustin Benicio Facundo Franco Gonzalo Lautaro Maximo Nahuel Ramiro Thiago Valentino Emiliano Joaquina Camila Renata
Adrien Alban Bastien Cyril Damien Emeric Florent Gaspard Hugo Jules Loic Mael Noe Remi Sacha Theo Yanis Amelie Camille Elise
Margaux Ophelie Romane Zoe
Aleksander Bogdan Damian Filip Grzegorz Jakub Kacper Lech Marek Oskar Piotr Radek Szymon Tadeusz Wojciech Zbigniew Agata Kasia Zofia
Ales Bohumil Dusan Jiri Karel Lubos Milan Ondrej Pavel Radim Tomas Vaclav Zdenek Andrej Boris Dmitri Fedor Gleb Ilya Kirill
Lev Mikhail Oleg Roman Stepan Timur Yuri Anya Daria Irina Mila Olga Vesna
Ante Branimir Davor Goran Hrvoje Ivan Josip Luka Mario Nikola Stipe Tvrtko Zoran Aleksa Bojan Dejan Lazar Marko Nemanja Vuk
Zlatan Edin Emir Haris Kenan Senad Amar Arben Besnik Dardan Fatos Ilir Valon Liridon
Andras Balazs Csaba Gergely Laszlo Mate Peter Tamas Zsolt Bence Dorka Reka Adrian Bogdan Cosmin Dorin Florin Ionut Mihai Razvan
Sorin Vlad Anastasios Christos Dimitris Giorgos Kostas Nikos Panos Stavros Thanos Yannis Eleni Katerina
Ahmet Burak Cem Emre Enes Hakan Kaan Kerem Mert Okan Selim Serkan Tolga Volkan Yusuf Zeki Aylin Defne Elif Zeynep
Adel Bilal Driss Farid Hakim Ilyas Karim Mehdi Nabil Omar Rachid Riyad Samir Tarek Youssef Yassine Zakaria Amira Leila Yasmin
Abdou Amadou Babacar Cheikh Demba Ibrahima Lamine Mamadou Moussa Ousmane Sadio Seydou Aissatou Fatou
Chidi Emeka Ikenna Kelechi Nnamdi Obinna Tunde Uche Femi Segun Ade Kunle Ngozi Chiamaka
Kofi Kwame Kwabena Yaw Kojo Abena Ama Akua Didier Yaya Serge Wilfried
Abebe Dawit Haile Kenenisa Tesfaye Yonas Amani Baraka Juma Jabari Kamau Otieno Wanjiru Zawadi Thabo Sipho Themba Lindiwe
Haruto Hiroshi Kaito Kenji Kenta Kota Riku Ryo Shota Sora Takumi Taro Yuto Yuki Aoi Hana Mei Sakura Yui
Minjun Seojun Jiho Doyun Hyun Jisung Taeyang Woojin Yejin Jiwoo Seoyeon
Arjun Dev Ishan Kabir Nikhil Rohan Sanjay Vikram Anjali Priya Kavya Farhan Imran Zain
Bao Duc Hieu Khoa Minh Quang Thanh Tuan Linh Mai Anh Wei Jun Hao Lei Ming Xin
Ari Eitan Gal Itai Noam Omri Tal Yoav Ziv Ayala Noa Shira
Aroha Kahu Manaia Tane Wiremu Koa Keanu Kalani Mana Nalu
""")

LAST = _words("""
Aalto Arnesen Bauer Berger Brandt Dahlgren Eklund Engel Falk Fjord Graf Hagen Holm Horn Iversen Jansson Kessler Krause Lang Lund
Lorenz Mohr Moller Nyberg Olsen Petersen Quist Roth Sandberg Schulz Seidel Strand Thiel Ulvaeus Vik Voss Wagner Wendt Wolff
Zimmer Ahlgren Brenner Carlsen Dietrich Ekberg Forsberg Gerber Hedlund Jung Keller Lindgren Maurer Norberg Ostberg Pfeiffer Ruud
Sjoberg Trapp Unger Winkler
Andersen Bakke Berglund Bjork Dahl Eriksen Fagerlund Gran Haugen Hellstrom Isaksen Johansen Kristiansen Lie Lindqvist Myhre
Nordin Nygaard Pedersen Rask Solberg Svendsen Tveit Wahlberg Wiklund Hakkinen Heikkinen Kallio Koskinen Laine Lehtonen Makela
Niemi Rantanen Salo Virtanen
Albrecht Becker Bergmann Busch Engelhardt Fischer Frank Fuchs Hartmann Heinrich Hoffmann Huber Jager Kaiser Klein Koch Kohler
Kraus Kuhn Lehmann Ludwig Mayer Meier Neumann Otto Pohl Richter Sauer Schaefer Scholz Schreiber Schubert Schwarz Sommer Stein
Vogel Vogt Walter Weber Weiss Werner Ziegler Bakker Bosman Dekker Hendriks Janssen Kok Kuipers Mulder Peeters Smit Timmermans
Visser Willems Wouters Brouwer Claes Dewulf Maes Lambrecht Verhoeven
Ashworth Barker Bennett Bishop Bradley Carter Chapman Clarke Cooper Dawson Ellis Fletcher Foster Gibson Graham Harper Hayes
Hughes Hunter Jennings Kemp Lawson Marsh Mitchell Morgan Murray Palmer Parker Porter Reid Shaw Spencer Stevens Sutton Thornton
Turner Wallace Ward Webb Whitfield Wilkins Brennan Byrne Callaghan Doherty Doyle Flanagan Gallagher Kavanagh Keane Lynch
McCarthy Moran Nolan Quinn Regan Sheridan Walsh Buchanan Cameron Drummond Fraser Lennox McLeod Munro Ross Sinclair Stewart
Abate Barone Bellini Benedetti Bianchi Bruno Caruso Conti Costa DeLuca Esposito Ferrari Ferraro Fontana Galli Gallo Greco
Leone Lombardi Mancini Marino Moretti Morelli Neri Pellegrini Rinaldi Ricci Rizzo Romano Rossi Russo Santoro Serra Testa
Valentini Villa Vitale Zanetti Zito Brambilla Colombo Cattaneo Ferri Marchetti Orsini Palumbo Sartori
Aguirre Alonso Arroyo Bermudez Blanco Cabrera Calvo Campos Castillo Cortes Delgado Dominguez Echeverria Fuentes Garrido Herrera
Iglesias Jimenez Lozano Marin Medina Molina Morales Navarro Nieto Ortega Pastor Pena Prieto Ramos Rubio Saez Santana Serrano
Soler Suarez Torres Vargas Vega Zamora Etxeberria Goikoetxea Arrieta Urquiza Ibarra Larranaga
Almeida Araujo Barbosa Cardoso Carvalho Correia Coutinho Duarte Fernandes Ferreira Figueiredo Gomes Lopes Machado Magalhaes
Marques Martins Mendes Monteiro Moreira Nogueira Oliveira Pereira Pinheiro Pinto Ribeiro Rocha Sousa Teixeira Vieira
Acosta Benitez Cardozo Godoy Gimenez Ledesma Maidana Paredes Quiroga Riquelme Sosa Valdez Zarate Bustos Leiva Olmedo
Arnaud Aubert Benoit Bertrand Blanchard Boucher Chevalier Clement Dubois Dufour Faure Fournier Garnier Gauthier Girard
Lacroix Lambert Laurent Lefebvre Leroy Marchand Mercier Moreau Perrin Picard Renaud Rousseau Roussel Vasseur Vidal
Adamski Baran Bielski Czarnecki Dabrowski Gorski Jankowski Kaczmarek Kowalski Krawczyk Lewandowicz Majewski Nowak Olszewski
Pawlak Sikora Wieczorek Wojcik Zielinski Zawadzki Benes Cerny Dvorak Hajek Horak Jelinek Kral Kucera Novak Pokorny Prochazka
Ruzicka Svoboda Vesely Zeman Hlinka Kovac Bondarenko Ivanov Kozlov Lebedev Morozov Orlov Petrov Popov Smirnov Sokolov Volkov
Babic Bilic Brozovic Horvat Juric Kovacevic Knezevic Maric Matic Pavlovic Peric Radic Tomic Vukovic Zupan Jovanovic Markovic
Nikolic Petrovic Stankovic Djokic Milinkovic Hodzic Begovic Mehmedovic Krasniqi Berisha Gashi Hoxha Shala
Balogh Farkas Fekete Horvath Kiss Kovacs Lakatos Meszaros Molnar Nagy Szabo Takacs Toth Varga Barbu Constantin Dumitru Florea
Georgescu Ionescu Lazar Moldovan Popescu Stan Stoica Alexiou Andreou Georgiou Karagiannis Konstantinou Nikolaidis Papadakis
Papadopoulos Pappas Vlachos
Aksoy Arslan Aydin Celik Demir Dogan Erdem Gunes Kaplan Kara Koc Kurt Ozdemir Ozturk Polat Sahin Tekin Yildiz Yilmaz Yuksel
Amrani Belkacem Benali Bensaid Boudiaf Chaouchi Djebbar Haddad Hamdi Khelifi Mansouri Mahrez Saidi Slimani Ziani Zidani
Bakr Farouk Hassan Mansour Nasser Rahman Salah Sharif
Ba Camara Cisse Diallo Diop Fall Faye Gueye Kante Keita Konate Mendy Ndiaye Niang Sarr Seck Sow Sylla Toure Traore
Adeyemi Afolabi Balogun Chukwu Eze Igwe Nwosu Obi Okafor Okeke Okonkwo Okoro Olawale Onuoha Osei Ugwu Mensah Asante Boateng
Owusu Appiah Agyeman Danso Kouassi Kone Yao Zokora
Bekele Gebre Kebede Tadesse Wolde Kiprono Kiptoo Mwangi Njoroge Ochieng Odhiambo Wekesa Banda Dlamini Khumalo Mokoena
Ndlovu Nkosi Zulu Moyo
Abe Fujita Hayashi Ikeda Inoue Ishikawa Kato Kimura Kobayashi Maeda Matsumoto Mori Nakamura Ogawa Okada Saito Sasaki Shimizu
Suzuki Takahashi Tanaka Ueda Watanabe Yamada Yamamoto Yoshida
Ahn Bae Cho Choi Han Hwang Jang Jeon Jung Kang Kwon Lim Moon Oh Seo Shin Song Yoon
Bhat Chopra Desai Iyer Joshi Kapoor Malhotra Mehta Nair Patel Rao Reddy Sharma Singh Verma Ahmed Chaudhry Hussain Qureshi
Bui Dang Do Ho Huynh Le Ngo Nguyen Pham Phan Tran Truong Vo Chen Huang Li Lin Liu Wang Wu Xu Yang Zhang Zhao Zhou
Avraham Ben-David Cohen Friedman Katz Levi Mizrahi Peretz Shapiro
Parata Tamihana Walker Kahale Keola Makoa
""")
