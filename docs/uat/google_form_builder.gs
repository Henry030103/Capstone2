/**
 * Builds the StockInsight usability questionnaire as a Google Form.
 *
 * How to use (about 2 minutes):
 *   1. Go to https://script.google.com and choose New project.
 *   2. Delete the sample code, paste this whole file, and fill in the three placeholders below.
 *   3. Choose the function "buildStockInsightForm" at the top and click Run.
 *   4. Google asks you to authorise the script to create a form in your Drive. Approve it.
 *   5. Open View > Logs (or Execution log) to find the edit link and the link to send to testers.
 *
 * The form is created in your own Google Drive. Nothing is sent anywhere else.
 */

const UNIVERSITY = '[university name]';
const YOUR_NAME = '[your name]';
const YOUR_CONTACT = '[your contact]';

const WEBSITE = 'https://capstone2-stockmarketdesk.streamlit.app';
const AGREE = ['1 \u2013 Strongly disagree', '2 \u2013 Disagree', '3 \u2013 Neutral', '4 \u2013 Agree', '5 \u2013 Strongly agree'];

function buildStockInsightForm() {
  const form = FormApp.create('StockInsight \u2013 Usability Evaluation Questionnaire');

  // ---- Section 1: introduction ------------------------------------------------------------
  form.setDescription(
    `Thank you for taking part in this evaluation of StockInsight, my final year project at ${UNIVERSITY}.\n\n` +
    'StockInsight is a stock market website that helps users understand a stock before they make their own ' +
    'decisions. It covers stocks listed in the United States and on Bursa Malaysia. For each stock, it shows ' +
    'how much the price may move over the next 20 trading days, which is called the risk outlook. It also ' +
    'shows whether the price is predicted to go up (Bullish) or down (Bearish) on the next trading day, and it ' +
    'explains the reason. The website also provides price charts, company information, a tool that shows what ' +
    'a past investment would be worth today, a watchlist and an AI assistant. It gives decision-support ' +
    'information only and is not financial advice.\n\n' +
    `Please open the website using this link: ${WEBSITE}. If you see a Log in page, please choose Explore as ` +
    'guest. On the next pages, you will complete a few tasks on the website and then answer some questions.\n\n' +
    'This evaluation tests the website, not you, so there are no right or wrong answers. Your participation is ' +
    'voluntary. Your answers will remain confidential and will be used for academic purposes only. Your email ' +
    'address is collected only so that I can contact you about this evaluation if needed. It will not be shared ' +
    'with anyone else. The form takes about 5 to 7 minutes to complete.');
  form.setProgressBar(true);
  form.setAllowResponseEdits(false);
  form.setShowLinkToRespondAgain(false);
  form.setCollectEmail(false);   // the email is asked as an ordinary required question in Section 2 instead

  // ---- Section 2: about you ---------------------------------------------------------------
  form.addPageBreakItem().setTitle('About you');
  form.addTextItem().setTitle('Name or nickname').setRequired(false);
  form.addTextItem().setTitle('Email address').setRequired(true)
      .setValidation(FormApp.createTextValidation().requireTextIsEmail()
          .setHelpText('Please enter a valid email address.').build());
  form.addMultipleChoiceItem().setTitle('Age group').setRequired(true)
      .setChoiceValues(['18\u201324', '25\u201334', '35\u201344', '45 and above']);
  form.addMultipleChoiceItem().setTitle('How much experience do you have with stocks or share trading?')
      .setRequired(true).setChoiceValues(['None', 'Beginner', 'Some experience', 'Experienced']);
  form.addMultipleChoiceItem().setTitle('How familiar are you with technical indicators such as Relative ' +
      'Strength Index (RSI) or Moving Average Convergence Divergence (MACD)?')
      .setRequired(true)
      .setChoiceValues(['Never heard of them', 'Heard of them', 'Use them sometimes', 'Use them often']);

  // ---- Section 3: tasks -------------------------------------------------------------------
  form.addPageBreakItem().setTitle('Tasks')
      .setHelpText('Please try these on the website, then tell us how each one went. Choose any stocks you ' +
                   'like. Apple, Microsoft and Maybank load fastest.');
  form.addGridItem().setTitle('How did each task go?').setRequired(true)
      .setRows([
        '1. Pick any US stock you like and find the date of its latest price',
        '2. Find that stock\'s risk level (Low, Medium or High)',
        '3. Find whether the model predicts Bullish (up) or Bearish (down) for the next trading day',
        '4. Change the price chart to show the last 3 months',
        '5. Click the "What if" tab and read what the amount shown would be worth today',
        '6. Switch to the Malaysian market and open any Malaysian stock'])
      .setColumns(['Done easily', 'Done with some difficulty', 'Could not do it']);

  // ---- Section 4: System Usability Scale --------------------------------------------------
  form.addPageBreakItem().setTitle('System Usability Scale (SUS)')
      .setHelpText('Based on your experience using the website, please say how much you agree with each statement.');
  form.addGridItem().setTitle('How strongly do you agree or disagree with each statement?').setRequired(true)
      .setRows([
        'I think I would like to use this website frequently',
        'I found the website unnecessarily complex',
        'I thought the website was easy to use',
        'I think I would need a technical person\'s help to use it',
        'I found the various functions well integrated',
        'I thought there was too much inconsistency',
        'Most people would learn to use it very quickly',
        'I found the website very cumbersome to use',
        'I felt very confident using the website',
        'I needed to learn a lot before I could get going'])
      .setColumns(AGREE);

  // ---- Section 5: views on the features ---------------------------------------------------
  form.addPageBreakItem().setTitle('Your views on the features');
  form.addGridItem().setTitle('How strongly do you agree or disagree with each statement?').setRequired(true)
      .setRows([
        'It was easy to find my way around the website',
        'The terms Bullish, Bearish and Low, Medium, High risk were clear',
        'The "Why this prediction?" explanation helped me understand the forecast',
        'The "What if I had bought?" feature was easy to use and useful',
        'It was clear that the website gives information, not financial advice',
        'I would trust this website as one input to my own decisions'])
      .setColumns(AGREE);

  // ---- Section 6: overall feedback --------------------------------------------------------
  form.addPageBreakItem().setTitle('Overall feedback');
  form.addScaleItem().setTitle('Overall, how satisfied are you with the website?').setRequired(true)
      .setBounds(1, 5).setLabels('Very dissatisfied', 'Very satisfied');
  form.addScaleItem().setTitle('How likely are you to use this website again?').setRequired(true)
      .setBounds(1, 5).setLabels('Definitely not', 'Definitely yes');
  const useful = form.addCheckboxItem().setTitle('Which features did you find most useful? (tick up to 2)')
      .setRequired(true)
      .setChoiceValues(['Risk outlook', 'Direction forecast', 'Why this prediction?', 'Biggest drop in 5 years',
                        'What if I had bought?', 'Watchlist', 'AI assistant', 'Bursa Malaysia stocks']);
  useful.setValidation(FormApp.createCheckboxValidation().requireSelectAtMost(2)
      .setHelpText('Please choose at most 2 features.').build());
  form.addParagraphTextItem().setTitle('What did you like most about the website?').setRequired(false);
  form.addParagraphTextItem().setTitle('What was confusing or difficult, or did anything look wrong?')
      .setRequired(false);
  form.addParagraphTextItem().setTitle('Any suggestions or other comments?').setRequired(false);

  // ---- After submit -----------------------------------------------------------------------
  form.setConfirmationMessage('Thank you! Your response has been recorded. Your feedback will help improve ' +
      `StockInsight. If you have any questions, please contact ${YOUR_NAME} at ${YOUR_CONTACT}.`);

  Logger.log('Edit the form here: ' + form.getEditUrl());
  Logger.log('Send this link to testers: ' + form.getPublishedUrl());
}
